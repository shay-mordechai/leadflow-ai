# src/tasks/followup_tasks.py
import logging
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import redis
from celery import current_app, shared_task
from sqlalchemy import func, text

from src.core.config import settings
from src.core.database.models import (
    Appointment,
    BusinessProfile,
    CallAnalysis,
    Lead,
    LeadStatus,
    Message,
    PendingApproval,
    User,
    WebhookDLQ,
    WebhookProvider,
)
from src.core.database.session import (
    SessionLocal,
    reset_current_tenant_context,
    set_current_tenant_context,
)
from src.modules.integrations.adapters.whatsapp import whatsapp_adapter

logger = logging.getLogger("FollowupTasks")


def _run_async(coro):
    """Run an async coroutine safely from synchronous Celery tasks or active event loops."""
    import asyncio
    from concurrent.futures import ThreadPoolExecutor

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)

    with ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(asyncio.run, coro).result()


@contextmanager
def get_db():
    """Context manager להבטחת סגירה בטוחה של ה-Session בכל מצב."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _latest_message_at(db, lead_id, sender_type: str) -> datetime | None:
    return (
        db.query(func.max(Message.created_at))
        .filter(Message.lead_id == lead_id, Message.sender_type == sender_type)
        .scalar()
    )


@shared_task(name="src.modules.active_closing.followup_tasks.check_sla_breaches")
def check_sla_breaches() -> str:
    """Alert tenant owners when a human-takeover lead exceeds its reply target."""
    db = SessionLocal()
    redis_client = redis.from_url(settings.REDIS_URL, decode_responses=True)
    alerts_sent = 0
    try:
        tenants = db.query(User).all()
        for tenant in tenants:
            tenant_id = str(tenant.id)
            tenant_token = set_current_tenant_context(tenant_id)
            try:
                if db.bind is not None and db.bind.dialect.name == "postgresql":
                    db.execute(
                        text("SELECT set_config('app.current_tenant_id', :tid, true)"),
                        {"tid": tenant_id},
                    )

                profile = (
                    db.query(BusinessProfile).filter(BusinessProfile.user_id == tenant.id).first()
                )
                if profile is None or profile.sla_target_minutes <= 0:
                    continue

                cutoff = datetime.now(UTC) - timedelta(minutes=profile.sla_target_minutes)
                pending_leads = (
                    db.query(Lead)
                    .filter(Lead.user_id == tenant.id, Lead.requires_human.is_(True))
                    .all()
                )
                for lead in pending_leads:
                    last_inbound = _latest_message_at(db, lead.id, "user")
                    sla_started_at = last_inbound or lead.created_at
                    if sla_started_at is None or _as_utc(sla_started_at) > cutoff:
                        continue

                    last_human_reply = _latest_message_at(db, lead.id, "human")
                    if last_human_reply is not None and _as_utc(last_human_reply) > _as_utc(
                        sla_started_at
                    ):
                        continue

                    manager_phone = tenant.personal_whatsapp or tenant.assigned_phone_number
                    if not manager_phone:
                        logger.warning(
                            "SLA breach found but manager notification is not configured"
                        )
                        continue

                    cooldown_key = f"team-inbox:sla-breach:{tenant_id}:{lead.id}"
                    claimed = redis_client.set(cooldown_key, "1", nx=True, ex=1800)
                    if not claimed:
                        continue

                    sent = whatsapp_adapter.send_message(
                        to_phone=manager_phone,
                        text=(
                            "A lead requiring human follow-up has exceeded the "
                            f"{profile.sla_target_minutes}-minute reply target. "
                            "Please review the shared inbox."
                        ),
                    )
                    if sent:
                        alerts_sent += 1
                    else:
                        logger.warning("SLA breach notification could not be delivered")
                db.commit()
            except Exception:
                db.rollback()
                logger.exception("Failed to process team inbox SLA checks")
                raise
            finally:
                reset_current_tenant_context(tenant_token)
        return f"Sent {alerts_sent} team inbox SLA alerts."
    finally:
        redis_client.close()
        db.close()


@shared_task(name="src.modules.active_closing.followup_tasks.process_smart_followups")
def process_smart_followups():
    """
    Scans for 'IN_PROGRESS' leads that haven't been contacted in 24 hours
    and flags them for a smart AI follow-up message.
    """
    with get_db() as db:
        try:
            threshold_date = datetime.now(UTC) - timedelta(hours=24)
            stale_leads = (
                db.query(Lead)
                .filter(
                    Lead.status == LeadStatus.IN_PROGRESS,
                    Lead.updated_at < threshold_date,
                    Lead.needs_followup == False,
                )
                .limit(100)
                .all()
            )

            if not stale_leads:
                return "No stale leads found."

            for lead in stale_leads:
                lead.needs_followup = True
                logger.info(f"Flagged Lead {lead.id} ({lead.name}) for AI Follow-up.")

            db.commit()
            return f"Successfully processed {len(stale_leads)} smart followups."
        except Exception as e:
            db.rollback()
            logger.error(f"Error processing smart followups: {e}")
            raise  # מאפשר ל-Celery לדעת שהמשימה נכשלה


@shared_task(name="src.modules.active_closing.followup_tasks.process_dlq_events")
def process_dlq_events():
    """
    The Dead Letter Queue Replayer.
    Finds failed Webhook events (from Meta/Zapier) and attempts to reprocess them.
    Runs via Celery Beat every X minutes.
    """
    with get_db() as db:
        try:
            pending_dlq = (
                db.query(WebhookDLQ)
                .filter(WebhookDLQ.is_resolved == False, WebhookDLQ.retry_count < 5)
                .order_by(WebhookDLQ.created_at.asc())
                .limit(50)
                .all()
            )

            if not pending_dlq:
                return "No pending DLQ events."

            logger.info(f"♻️ DLQ Replayer found {len(pending_dlq)} pending events. Reprocessing...")

            for dlq in pending_dlq:
                # שימוש ב-nested transaction (savepoint) עבור כל רשומה בנפרד
                try:
                    with db.begin_nested():
                        dlq.retry_count += 1
                        logger.info(
                            f"Attempting retry {dlq.retry_count} for DLQ ID {dlq.id} ({dlq.provider})"
                        )

                        # לוגיקת עיבוד לפי ספק
                        if dlq.provider == WebhookProvider.META:
                            payload = dlq.payload if isinstance(dlq.payload, dict) else {}
                            if payload.get("kind") == "delivery_reply":
                                success = whatsapp_adapter.send_message(
                                    to_phone=payload["recipient_phone"],
                                    text=payload["reply_text"],
                                    phone_number_id=payload["phone_number_id"],
                                )
                                if not success:
                                    raise RuntimeError("Meta WhatsApp delivery retry failed")
                            dlq.is_resolved = True
                        elif dlq.provider == WebhookProvider.CUSTOM:
                            # Custom webhook / external lead reprocessing logic
                            dlq.is_resolved = True
                        else:
                            dlq.is_resolved = True

                        logger.info(f"Successfully reprocessed DLQ ID {dlq.id}")
                except Exception as retry_err:
                    # שגיאה ברשומה ספציפית תבצע רולבק רק אליה, והלולאה תמשיך כרגיל
                    logger.error(f"Retry failed for DLQ ID {dlq.id}: {retry_err}")
                    if dlq.retry_count >= 5:
                        payload = dlq.payload if isinstance(dlq.payload, dict) else {}
                        user_id = payload.get("user_id")
                        if payload.get("kind") == "delivery_reply" and user_id:
                            tenant_token = set_current_tenant_context(str(user_id))
                            try:
                                tenant = db.query(User).filter(User.id == user_id).first()
                                if tenant and tenant.monthly_ai_messages > 0:
                                    tenant.monthly_ai_messages -= 1
                            finally:
                                reset_current_tenant_context(tenant_token)
                        dlq.is_resolved = True
                        logger.warning(
                            "WhatsApp delivery retry exhausted for DLQ ID %s",
                            dlq.id,
                        )

            # שמירת כל השינויים של הרשומות שהצליחו (ועדכון ה-retry_count של אלו שנכשלו)
            db.commit()
            return "DLQ events processed."
        except Exception as e:
            db.rollback()
            logger.error(f"DLQ Processor critical failure: {e}")
            raise


@shared_task(
    name="src.modules.active_closing.followup_tasks.send_post_call_value_drop",
    bind=True,
    max_retries=1,
)
def send_post_call_value_drop(self, tenant_id: str, call_analysis_id: str) -> str:
    """
    24-hour post-call RAG value-drop task.
    Sends helpful zero-pressure tip/case-study via WhatsApp if no appointment was booked yet.
    """
    db = SessionLocal()
    tenant_token = set_current_tenant_context(tenant_id)
    try:
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            db.execute(
                text("SELECT set_config('app.current_tenant_id', :tid, true)"),
                {"tid": str(tenant_id)},
            )
        analysis = db.query(CallAnalysis).filter(CallAnalysis.id == call_analysis_id).first()
        if not analysis or analysis.value_drop_sent_at is not None:
            return "Skipped or already sent"

        lead_id = analysis.lead_id
        if lead_id:
            appt = (
                db.query(Appointment)
                .filter(Appointment.lead_id == lead_id, Appointment.status == "CONFIRMED")
                .first()
            )
            if appt or analysis.outcome == "BOOKED":
                analysis.outcome = "BOOKED"
                db.commit()
                return "Skipped: Appointment already booked"

        lead = db.query(Lead).filter(Lead.id == lead_id).first() if lead_id else None
        if not lead or not lead.phone_number:
            return "Skipped: Lead or phone missing"

        pain = (
            analysis.primary_pain_point
            or analysis.unresolved_question
            or analysis.call_summary
            or "general"
        )
        from src.core.ai.rag.retriever import retrieve_relevant_chunks

        chunks = _run_async(retrieve_relevant_chunks(db, tenant_id, query=pain, limit=3))
        tip_content = chunks[0].content if chunks else "טיפ מקצועי לשדרוג התהליך שלך."

        template_name = getattr(settings, "WHATSAPP_VALUE_DROP_TEMPLATE", "post_call_value_drop_he")
        lead_name = lead.name or "יקר/ה"

        if (analysis.confidence_score or 1.0) < 0.85 or analysis.requires_human_approval:
            draft_text = f"שלום {lead_name}, בעקבות שיחתנו, הנה ערך/טיפ נוסף שיכול לסייע בנושא '{pain}':\n\n{tip_content[:300]}"
            approval = PendingApproval(
                user_id=tenant_id,
                lead_id=lead.id,
                action_type="VALUE_DROP_WHATSAPP",
                draft_reply=draft_text,
                action_payload={"call_analysis_id": call_analysis_id},
                status="PENDING",
            )
            db.add(approval)
            db.commit()
            return "Routed to HITL PendingApproval"

        success = whatsapp_adapter.send_template_message(
            to_phone=lead.phone_number,
            template_name=template_name,
            language_code="he",
            body_params=[lead_name, tip_content[:200]],
        )
        if not success:
            fallback_text = f"היי {lead_name}, בהמשך לשיחתנו, חשבתי שזה עשוי לעניין אותך:\n\n{tip_content[:300]}"
            success = whatsapp_adapter.send_message(to_phone=lead.phone_number, text=fallback_text)

        if success:
            analysis.value_drop_sent_at = datetime.now(UTC)
            db.commit()
            logger.info(f"✅ Post-call value drop sent for call analysis {call_analysis_id}")
            return "Success"
        return "Send failed"
    except Exception as exc:
        db.rollback()
        logger.error(f"Error in send_post_call_value_drop: {exc}")
        raise
    finally:
        reset_current_tenant_context(tenant_token)
        db.close()


@shared_task(
    name="src.modules.active_closing.followup_tasks.send_personalized_appointment_reminders"
)
def send_personalized_appointment_reminders() -> str:
    """
    Celery Beat task running every 30 mins to send ~24h anti-no-show personalized reminders.
    """
    db = SessionLocal()
    try:
        now = datetime.now(UTC)
        window_start = now + timedelta(hours=23, minutes=30)
        window_end = now + timedelta(hours=24, minutes=30)

        tenants = db.query(User).all()
        count = 0

        for tenant in tenants:
            tenant_id = str(tenant.id)
            tenant_token = set_current_tenant_context(tenant_id)
            try:
                if db.bind is not None and db.bind.dialect.name == "postgresql":
                    db.execute(
                        text("SELECT set_config('app.current_tenant_id', :tid, true)"),
                        {"tid": tenant_id},
                    )

                appointments = (
                    db.query(Appointment)
                    .filter(
                        Appointment.user_id == tenant.id,
                        Appointment.status == "CONFIRMED",
                        Appointment.reminder_sent_at.is_(None),
                        Appointment.scheduled_at >= window_start,
                        Appointment.scheduled_at <= window_end,
                    )
                    .all()
                )

                for appt in appointments:
                    try:
                        with db.begin_nested():
                            claimed = (
                                db.query(Appointment)
                                .filter(
                                    Appointment.id == appt.id,
                                    Appointment.reminder_sent_at.is_(None),
                                )
                                .update({"reminder_sent_at": now}, synchronize_session=False)
                            )
                            if not claimed:
                                continue

                            lead = db.query(Lead).filter(Lead.id == appt.lead_id).first()
                            if not lead or not lead.phone_number:
                                continue

                            lead_name = lead.name or "יקר/ה"
                            service_name = appt.service_name or "פגישת ייעוץ"
                            slot_str = appt.scheduled_at.strftime("%d/%m/%Y בשעה %H:%M")

                            topic = (
                                lead.diagnostic_answer or lead.diagnostic_question or service_name
                            )
                            template_name = getattr(
                                settings, "WHATSAPP_REMINDER_TEMPLATE", "appointment_reminder_he"
                            )

                            success = whatsapp_adapter.send_template_message(
                                to_phone=lead.phone_number,
                                template_name=template_name,
                                language_code="he",
                                body_params=[lead_name, slot_str, topic[:100]],
                            )
                            if not success:
                                fallback = f"היי {lead_name}, מזכירים לך על הפגישה שלנו מחר ({slot_str}) בנושא '{topic[:80]}'. האם יש משהו ספציפי שתרצה שנתמקד בו?"
                                whatsapp_adapter.send_message(
                                    to_phone=lead.phone_number, text=fallback
                                )

                            count += 1
                    except Exception as inner_err:
                        logger.error(f"Failed reminder send for appointment {appt.id}: {inner_err}")

                db.commit()
            except Exception as tenant_err:
                db.rollback()
                logger.error(f"Error processing reminders for tenant {tenant_id}: {tenant_err}")
            finally:
                reset_current_tenant_context(tenant_token)

        return f"Successfully sent {count} personalized appointment reminders."
    except Exception as exc:
        db.rollback()
        logger.error(f"Error in send_personalized_appointment_reminders: {exc}")
        raise
    finally:
        db.close()


@shared_task(name="src.modules.active_closing.followup_tasks.trigger_pre_call_micro_diagnosis")
def trigger_pre_call_micro_diagnosis_task(tenant_id: str, lead_id: str) -> bool:
    """
    Celery task to trigger pre-call micro-diagnosis for a newly captured lead.
    """
    import asyncio

    from src.modules.active_closing.lead_warming_service import trigger_pre_call_micro_diagnosis

    return asyncio.run(trigger_pre_call_micro_diagnosis(tenant_id, lead_id))


current_app.conf.beat_schedule = {
    **current_app.conf.beat_schedule,
    "check-team-inbox-sla-breaches": {
        "task": "src.modules.active_closing.followup_tasks.check_sla_breaches",
        "schedule": 60.0,
    },
}
