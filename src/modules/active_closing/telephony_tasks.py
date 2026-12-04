import asyncio
import logging
import os
import tempfile
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

import httpx
from sqlalchemy import text
from sqlalchemy.orm import Session

from src.core.ai.whisper import (
    _REMOTE_AUDIO_SUFFIXES,
    MAX_REMOTE_AUDIO_SIZE,
    _is_approved_media_url,
    whisper_service,
)
from src.core.config import settings
from src.core.database.models import (
    BusinessProfile,
    CallAnalysis,
    Lead,
    LeadSource,
    LeadStatus,
    Message,
    User,
)
from src.core.database.session import (
    SessionLocal,
    reset_current_tenant_context,
    set_current_tenant_context,
)
from src.core.security.pii import mask_phone
from src.core.security.plan_entitlements import PremiumQuotaExceeded
from src.modules.active_closing.call_copilot_service import call_copilot_service
from src.modules.integrations.adapters.whatsapp import whatsapp_adapter
from src.worker import celery_app

logger = logging.getLogger("TelephonyTask")


def _get_recording_auth(recording_url: str) -> tuple[str, str] | None:
    """Return HTTP Basic Auth credentials for Twilio media URLs when configured."""
    host = (urlsplit(recording_url).hostname or "").lower()
    if (
        (host == "api.twilio.com" or host.endswith(".twilio.com"))
        and settings.TWILIO_ACCOUNT_SID
        and settings.TWILIO_AUTH_TOKEN
    ):
        return (settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)
    return None


@celery_app.task(
    name="src.modules.active_closing.telephony_tasks.dispatch_missed_call_recovery",
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=3,
)
def dispatch_missed_call_recovery(
    self,
    tenant_id: str,
    caller_number: str,
    call_sid: str,
) -> str:
    """Upsert a missed-call lead and send its WhatsApp diagnostic Utility Template."""
    db: Session = SessionLocal()
    tenant_token = set_current_tenant_context(tenant_id)
    try:
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            db.execute(
                text("SELECT set_config('app.current_tenant_id', :tid, true)"),
                {"tid": str(tenant_id)},
            )

        lead = (
            db.query(Lead)
            .filter(Lead.user_id == tenant_id, Lead.phone_number == caller_number)
            .first()
        )
        if lead is None:
            lead = Lead(
                user_id=tenant_id,
                name=f"Caller {caller_number[-4:]}",
                phone_number=caller_number,
                source=LeadSource.TELEPHONY,
                status=LeadStatus.NEW,
            )
            db.add(lead)
        else:
            lead.source = LeadSource.TELEPHONY

        tenant = db.query(User).filter(User.id == tenant_id).first()
        if tenant is None:
            raise ValueError("Missed-call tenant was not found")
        profile = db.query(BusinessProfile).filter(BusinessProfile.user_id == tenant_id).first()
        db.commit()

        lead_name = lead.name or "יקר/ה"
        business_name = (
            (profile.business_name if profile else None) or tenant.business_name or "העסק שלנו"
        )
        diagnostic_opener = lead.diagnostic_question or "מה רצית לברר? נשמח לעזור לך."
        template_name = settings.WHATSAPP_DIAGNOSTIC_TEMPLATE or "pre_call_diagnosis_he"
        sent = whatsapp_adapter.send_template_message(
            to_phone=caller_number,
            template_name=template_name,
            language_code="he",
            body_params=[lead_name, diagnostic_opener, business_name],
            access_token=profile.meta_access_token if profile else None,
        )
        if not sent:
            raise RuntimeError("Missed-call WhatsApp template delivery failed")

        logger.info(
            "Missed-call WhatsApp template sent for call_sid=%s, caller=%s",
            call_sid,
            mask_phone(caller_number),
        )
        return "Success"
    finally:
        reset_current_tenant_context(tenant_token)
        db.close()


@celery_app.task(name="process_post_call_recording", bind=True, max_retries=3)
def process_post_call_recording(
    self,
    tenant_id: str,
    call_sid: str,
    from_number: str,
    to_number: str,
    recording_url: str,
) -> str:
    """Download recording securely, transcribe with Whisper, and route post-call actions."""
    logger.info("Starting post-call processing for call_sid=%s, tenant=%s", call_sid, tenant_id)
    tmp_path: str | None = None
    db: Session = SessionLocal()

    async def _run_pipeline() -> None:
        nonlocal tmp_path
        auth = _get_recording_auth(recording_url)
        async with (
            httpx.AsyncClient(follow_redirects=False, timeout=15.0, auth=auth) as client,
            client.stream("GET", recording_url) as response,
        ):
            response.raise_for_status()
            media_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
            suffix = _REMOTE_AUDIO_SUFFIXES.get(media_type, ".wav")

            total_bytes = 0
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp_file:
                tmp_path = tmp_file.name
                os.fchmod(tmp_file.fileno(), 0o600)
                async for chunk in response.aiter_bytes():
                    total_bytes += len(chunk)
                    if total_bytes > MAX_REMOTE_AUDIO_SIZE:
                        raise ValueError("Recording exceeds maximum allowed size")
                    tmp_file.write(chunk)

            if total_bytes == 0:
                raise ValueError("Recording audio body is empty")

        transcript_text = await whisper_service.transcribe_local_file(tmp_path)
        if not transcript_text or not transcript_text.strip():
            raise ValueError("Transcription returned empty text")

        logger.info(
            "Transcription completed for call_sid=%s (chars=%d)", call_sid, len(transcript_text)
        )
        await call_copilot_service.analyze_and_route_call(
            db=db,
            tenant_id=tenant_id,
            call_sid=call_sid,
            from_number=from_number,
            to_number=to_number,
            transcript=transcript_text,
        )

    try:
        if not _is_approved_media_url(recording_url):
            raise ValueError("Recording URL host is not approved")

        asyncio.run(_run_pipeline())
        return "Success"

    except (ValueError, PremiumQuotaExceeded) as exc:
        # Non-transient validation or security error; do not retry.
        logger.info("Aborting post-call task for call_sid=%s (%s)", call_sid, type(exc).__name__)
        return "Aborted"

    except Exception as exc:
        backoff = 15 * (2**self.request.retries)
        logger.error(
            "Transient error processing call_sid=%s (retrying in %ds): %s",
            call_sid,
            backoff,
            exc,
        )
        raise self.retry(exc=exc, countdown=backoff)

    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError as cleanup_err:
                logger.warning("Failed to remove temp audio file %s: %s", tmp_path, cleanup_err)
        db.close()


def _update_call_analysis_status(tenant_id: str, call_sid: str | None, new_status: str) -> None:
    """Persist delivery status on CallAnalysis under the tenant RLS context."""
    if not call_sid:
        return
    db: Session = SessionLocal()
    tenant_token = set_current_tenant_context(tenant_id)
    try:
        record = db.query(CallAnalysis).filter(CallAnalysis.call_sid == call_sid).first()
        if record:
            record.status = new_status
            db.commit()
    except Exception as exc:
        db.rollback()
        logger.warning("Failed to update CallAnalysis status for call_sid=%s: %s", call_sid, exc)
    finally:
        reset_current_tenant_context(tenant_token)
        db.close()


def _is_within_whatsapp_service_window(
    tenant_id: str,
    to_phone: str,
) -> tuple[bool, str, str]:
    """Check recent inbound customer activity under the tenant RLS context."""
    clean_phone = "".join(ch for ch in (to_phone or "") if ch.isdigit())
    db: Session = SessionLocal()
    tenant_token = set_current_tenant_context(tenant_id)
    try:
        lead = (
            db.query(Lead)
            .filter(Lead.user_id == tenant_id, Lead.phone_number.in_([to_phone, clean_phone]))
            .first()
        )
        if not lead:
            return False, "יקר/ה", "העסק שלנו"

        cutoff = datetime.now(UTC) - timedelta(hours=24)
        latest_inbound = (
            db.query(Message.created_at)
            .filter(
                Message.lead_id == lead.id,
                Message.sender_type == "user",
                Message.created_at >= cutoff,
            )
            .order_by(Message.created_at.desc())
            .first()
        )

        tenant = db.query(User).filter(User.id == tenant_id).first()
        lead_name = lead.name or "יקר/ה"
        business_name = getattr(tenant, "business_name", None) or "העסק שלנו"
        return latest_inbound is not None, lead_name, business_name
    except Exception as exc:
        logger.warning(
            "Failed to determine WhatsApp service window for tenant=%s: %s",
            tenant_id,
            exc,
        )
        return False, "יקר/ה", "העסק שלנו"
    finally:
        reset_current_tenant_context(tenant_token)
        db.close()


@celery_app.task(name="send_post_call_whatsapp", bind=True, max_retries=1)
def send_post_call_whatsapp(
    self,
    tenant_id: str,
    to_phone: str,
    topic: str,
    answer: str,
    call_sid: str | None = None,
) -> str:
    """
    Send delayed post-call WhatsApp follow-up (countdown=120).
    Fails gracefully if the number is undeliverable or a landline without retry loops.
    """
    logger.info(
        "Sending delayed post-call WhatsApp to %s for tenant=%s", mask_phone(to_phone), tenant_id
    )
    try:
        active_window, lead_name, business_name = _is_within_whatsapp_service_window(
            tenant_id, to_phone
        )
        if active_window:
            message_text = (
                f"שלום! בהמשך לשיחתנו על {topic or 'נושא השיחה'}, הנה תשובה לשאלתך:\n\n{answer}"
            )
            success = whatsapp_adapter.send_message(to_phone=to_phone, text=message_text)
        else:
            success = whatsapp_adapter.send_proactive_lead_welcome(
                to_phone=to_phone,
                lead_name=lead_name,
                business_name=business_name,
            )
        if not success:
            logger.warning(
                "WhatsApp send failed or skipped for %s (likely landline or outside 24h window).",
                mask_phone(to_phone),
            )
            _update_call_analysis_status(tenant_id, call_sid, "SKIPPED_NO_WHATSAPP")
            return "Skipped No WhatsApp"

        _update_call_analysis_status(tenant_id, call_sid, "WHATSAPP_SENT")
        return "Success"
    except Exception as exc:
        logger.warning("Graceful fallback: WhatsApp post-call send skipped due to error: %s", exc)
        _update_call_analysis_status(tenant_id, call_sid, "SKIPPED_NO_WHATSAPP")
        return "Skipped No WhatsApp"
