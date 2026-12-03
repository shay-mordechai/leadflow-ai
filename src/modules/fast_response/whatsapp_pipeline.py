import inspect
import json
import logging
import os
import re
from typing import Any

import bleach
import httpx
from google import genai
from google.genai import types
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.core.database.models import (
    AIAgent,
    BusinessProfile,
    Lead,
    LeadSource,
    LeadStatus,
    Message,
    PhoneNumber,
    PlanTier,
    User,
    WebhookDLQ,
    WebhookProvider,
)
from src.core.database.session import (
    AsyncSessionLocal,
    reset_current_tenant_context,
    set_current_tenant_context,
)
from src.core.schemas.ai_response import WhatsAppAgentResponse
from src.modules.integrations.adapters.meta_capi import meta_capi_adapter

logger = logging.getLogger("WhatsAppPipeline")

STARTER_MESSAGE_LIMIT = 10
PRO_MESSAGE_LIMIT = 2000
MAX_AUTOMATED_TURNS = 15
MAX_OUTPUT_TOKENS = 512
GEMINI_REQUEST_TIMEOUT_MS = 7_000
GRAPH_API_VERSION = "v21.0"


def _create_gemini_client() -> genai.Client:
    """Create a client with a bounded network timeout for all Gemini operations."""
    return genai.Client(
        api_key=settings.GOOGLE_API_KEY,
        http_options=types.HttpOptions(timeout=GEMINI_REQUEST_TIMEOUT_MS),
    )


def _build_generation_config(system_instruction: str) -> types.GenerateContentConfig:
    """Build structured-output settings with an explicit token budget."""
    return types.GenerateContentConfig(
        system_instruction=system_instruction,
        response_mime_type="application/json",
        response_schema=WhatsAppAgentResponse,
        max_output_tokens=MAX_OUTPUT_TOKENS,
        temperature=0.2,
    )


def _turn_limit_reached(inbound_turn_count: int) -> bool:
    """Return whether the conversation has reached the automated-turn safety cap."""
    return inbound_turn_count >= MAX_AUTOMATED_TURNS


async def _reserve_ai_message_credit(
    db: AsyncSession,
    user_id: Any,
    max_message_count: int,
) -> int | None:
    """Atomically reserve one monthly AI message slot if the tenant has quota left."""
    statement = (
        update(User)
        .where(
            User.id == user_id,
            User.monthly_ai_messages < max_message_count,
        )
        .values(monthly_ai_messages=User.monthly_ai_messages + 1)
        .returning(User.monthly_ai_messages)
    )
    result = await db.execute(statement)
    return result.scalar_one_or_none()


async def _safe_db_commit(db: Any) -> None:
    """Commit an active transaction without hiding transaction errors."""
    in_transaction = getattr(db, "in_transaction", None)
    if in_transaction and in_transaction():
        result = db.commit()
        if inspect.isawaitable(result):
            await result


async def _safe_db_rollback(db: Any) -> None:
    """Roll back an active transaction without hiding transaction errors."""
    in_transaction = getattr(db, "in_transaction", None)
    if in_transaction and in_transaction():
        result = db.rollback()
        if inspect.isawaitable(result):
            await result


async def _dispatch_meta_conversion(
    db: AsyncSession,
    user_id: Any,
    lead_id: Any,
    event_name: str,
    event_id: str,
) -> None:
    tenant_token = set_current_tenant_context(str(user_id))
    try:
        lead = await db.get(Lead, lead_id)
        profile = await db.scalar(
            select(BusinessProfile).where(BusinessProfile.user_id == user_id).limit(1)
        )
        await _safe_db_commit(db)
        if lead is None or profile is None or not profile.meta_pixel_id:
            return

        access_token = profile.meta_capi_access_token or profile.meta_access_token
        if not access_token:
            logger.info("Meta CAPI conversion skipped because tenant credentials are incomplete")
            return

        await meta_capi_adapter.send_event(
            pixel_id=profile.meta_pixel_id,
            access_token=access_token,
            event_name=event_name,
            event_id=event_id,
            phone_number=lead.phone_number,
            email=lead.email,
            ctwa_clid=lead.ctwa_clid,
        )
    finally:
        reset_current_tenant_context(tenant_token)


async def _rollback_before_credit_release(db: Any) -> None:
    """Await rollback when supported before releasing a reserved credit."""
    result = db.rollback()
    if inspect.isawaitable(result):
        await result


async def _release_ai_message_credit(db: AsyncSession, user_id: Any) -> bool:
    """Return a reserved usage slot after inference or delivery fails."""
    statement = (
        update(User)
        .where(
            User.id == user_id,
            User.monthly_ai_messages > 0,
        )
        .values(monthly_ai_messages=User.monthly_ai_messages - 1)
        .returning(User.monthly_ai_messages)
    )
    try:
        # Ensure any existing read transaction on the session is rolled back before beginning a new write transaction
        await _safe_db_rollback(db)
        async with db.begin():
            result = await db.execute(statement)
            return result.scalar_one_or_none() is not None
    except Exception as error:
        logger.error(
            "Failed to release AI message reservation for user %s (%s)",
            user_id,
            type(error).__name__,
        )
        return False


def _digits_only(value: str | None) -> str:
    return "".join(character for character in (value or "") if character.isdigit())


def _extract_text_body(message: dict[str, Any]) -> str | None:
    message_type = message.get("type")
    if message_type == "text":
        body = (message.get("text") or {}).get("body")
        return body.strip() if isinstance(body, str) and body.strip() else None
    if message_type == "button":
        text = (message.get("button") or {}).get("text")
        return text.strip() if isinstance(text, str) and text.strip() else None
    if message_type == "interactive":
        text_body, _, _ = _extract_interactive_data(message)
        return text_body
    return None


def _sanitize_interactive_value(value: Any) -> str:
    if isinstance(value, list):
        value = ", ".join(str(item) for item in value if isinstance(item, (str, int, float)))
    elif not isinstance(value, (str, int, float, bool)):
        return ""
    return bleach.clean(str(value), tags=[], attributes={}, strip=True).strip()[:1000]


def _extract_interactive_data(
    message: dict[str, Any],
) -> tuple[str | None, str | None, dict[str, str]]:
    interactive = message.get("interactive") or {}
    if not isinstance(interactive, dict):
        return None, None, {}

    for reply_type in ("button_reply", "list_reply"):
        reply = interactive.get(reply_type) or {}
        if isinstance(reply, dict):
            title = _sanitize_interactive_value(reply.get("title"))
            reply_id = _sanitize_interactive_value(reply.get("id"))
            if title or reply_id:
                return title or reply_id, reply_id or None, {}

    flow_reply = interactive.get("nfm_reply") or {}
    response_json = flow_reply.get("response_json") if isinstance(flow_reply, dict) else None
    try:
        response = json.loads(response_json) if isinstance(response_json, str) else response_json
    except json.JSONDecodeError:
        logger.warning("Ignoring malformed WhatsApp Flow response JSON")
        return None, None, {}
    if not isinstance(response, dict):
        return None, None, {}

    answers = response.get("answers")
    if not isinstance(answers, dict):
        answers = {
            key: value
            for key, value in response.items()
            if key not in {"flow_token", "flow_action", "flow_id", "screen", "screen_id"}
        }

    sanitized_answers: dict[str, str] = {}
    for key, value in list(answers.items())[:50]:
        safe_key = re.sub(r"[^a-zA-Z0-9_]", "_", str(key).strip().lower())[:64]
        safe_value = _sanitize_interactive_value(value)
        if safe_key and safe_value:
            sanitized_answers[safe_key] = safe_value
    if not sanitized_answers:
        return None, None, {}

    answer_text = "; ".join(f"{key}: {value}" for key, value in sanitized_answers.items())
    slot_reply = next(
        (
            sanitized_answers[key]
            for key in ("appointment_slot", "booking_slot", "selected_slot", "slot_id")
            if key in sanitized_answers
        ),
        None,
    )
    return answer_text, slot_reply, sanitized_answers


def _apply_flow_answers(lead: Lead, answers: dict[str, str]) -> None:
    state = dict(lead.extracted_state) if isinstance(lead.extracted_state, dict) else {}
    state["flow_answers"] = answers
    lead.extracted_state = state

    lead_fields = {
        "name": ("name", "full_name"),
        "email": ("email",),
        "city": ("city",),
    }
    for field, aliases in lead_fields.items():
        value = next((answers[key] for key in aliases if answers.get(key)), None)
        if value:
            setattr(lead, field, value)

    diagnostic_answer = next(
        (
            answers[key]
            for key in ("diagnostic_answer", "answer", "primary_challenge", "challenge", "goal")
            if answers.get(key)
        ),
        None,
    )
    if diagnostic_answer:
        lead.diagnostic_answer = diagnostic_answer

    score = answers.get("qualification_score")
    if score and score.isdecimal() and 0 <= int(score) <= 100:
        lead.qualification_score = int(score)


def _persist_ctwa_referral(lead: Lead, message: dict[str, Any]) -> None:
    referral = message.get("referral")
    click_id = referral.get("ctwa_clid") if isinstance(referral, dict) else None
    if isinstance(click_id, str) and click_id.strip():
        lead.ctwa_clid = click_id.strip()[:512]


async def _resolve_tenant(
    db: AsyncSession,
    metadata: dict[str, Any],
) -> tuple[User | None, PhoneNumber | None]:
    phone_number_id = (metadata.get("phone_number_id") or "").strip()
    display_phone = _digits_only(metadata.get("display_phone_number"))
    phone_record = None
    is_postgresql = db.bind.dialect.name == "postgresql"
    if is_postgresql:
        await db.execute(text("SELECT set_config('app.rls_bypass', 'on', true)"))
    try:
        if phone_number_id:
            phone_record = await db.scalar(
                select(PhoneNumber).where(PhoneNumber.provider_id == phone_number_id).limit(1)
            )

        if phone_record is None and display_phone:
            phone_tail = display_phone[-9:] if len(display_phone) >= 9 else display_phone
            phone_record = await db.scalar(
                select(PhoneNumber).where(PhoneNumber.number.contains(phone_tail)).limit(1)
            )
    finally:
        if is_postgresql:
            await db.execute(text("SELECT set_config('app.rls_bypass', 'off', true)"))

    if phone_record is not None:
        user = await db.get(User, phone_record.owner_id)
        if user is not None and is_postgresql:
            await db.execute(
                text("SELECT set_config('app.current_tenant_id', :tenant_id, true)"),
                {"tenant_id": str(user.id)},
            )
        return user, phone_record

    if display_phone:
        phone_tail = display_phone[-9:] if len(display_phone) >= 9 else display_phone
        user = await db.scalar(
            select(User).where(User.assigned_phone_number.contains(phone_tail)).limit(1)
        )
        if user is not None and is_postgresql:
            await db.execute(
                text("SELECT set_config('app.current_tenant_id', :tenant_id, true)"),
                {"tenant_id": str(user.id)},
            )
        return user, None
    return None, None


async def send_whatsapp_message(
    phone_number_id: str,
    recipient_phone: str,
    text: str,
) -> str | None:
    """Send a text message through Meta Graph API and return its message ID."""
    if not text.strip():
        raise ValueError("Phone number ID, recipient, and message text are required")
    return await _send_whatsapp_payload(
        phone_number_id,
        recipient_phone,
        {
            "type": "text",
            "text": {"preview_url": False, "body": text},
        },
    )


async def _send_whatsapp_payload(
    phone_number_id: str,
    recipient_phone: str,
    message_payload: dict[str, Any],
) -> str | None:
    """Send a text or interactive message through Meta Graph API."""
    # Prefer explicit WHATSAPP_API_TOKEN override (used in tests), falling back to META_ACCESS_TOKEN
    token = (
        os.getenv("WHATSAPP_API_TOKEN")
        or settings.messaging_access_token
        or os.getenv("META_ACCESS_TOKEN")
        or ""
    ).strip()
    clean_phone = _digits_only(recipient_phone)
    if not token:
        raise RuntimeError("WHATSAPP_API_TOKEN is not configured")
    if not phone_number_id or not clean_phone:
        raise ValueError("Phone number ID and recipient are required")

    url = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{phone_number_id}/messages"
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": clean_phone,
        **message_payload,
    }
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx.AsyncClient(timeout=httpx.Timeout(20.0)) as http_client:
        response = await http_client.post(url, json=payload, headers=headers)
        response.raise_for_status()

    response_payload = response.json()
    messages = response_payload.get("messages") or []
    return messages[0].get("id") if messages and isinstance(messages[0], dict) else None


async def _confirm_booking_slot(
    db: AsyncSession,
    user: User,
    lead: Lead,
    metadata: dict[str, Any],
    phone_record: PhoneNumber | None,
    sender_id: str,
    reply_text: str,
    reply_id: str | None,
) -> bool:
    if not isinstance(lead.extracted_state, dict):
        return False
    proposed_slots = lead.extracted_state.get("proposed_slots")
    if not isinstance(proposed_slots, list):
        return False

    from datetime import UTC, date, datetime, time

    from src.core.database.models import Appointment
    from src.modules.active_closing.lead_warming_service import match_booking_slot_reply

    matched_slot = match_booking_slot_reply(reply_id or reply_text, proposed_slots)
    if not matched_slot:
        return False

    slot_date = date.fromisoformat(matched_slot["date"])
    slot_time = time.fromisoformat(matched_slot["time"])
    scheduled_dt = datetime.combine(slot_date, slot_time).replace(tzinfo=UTC)
    db.add(
        Appointment(
            user_id=user.id,
            lead_id=lead.id,
            scheduled_at=scheduled_dt,
            status="CONFIRMED",
            service_name="פגישת ייעוץ / תיאום מהיר",
        )
    )
    lead.needs_followup = False
    updated_state = dict(lead.extracted_state)
    updated_state.pop("proposed_slots", None)
    lead.extracted_state = updated_state
    confirmed_reply = f"מעולה! הפגישה נקבעה בהצלחה ל-{matched_slot['label']}. מחכים לראותך!"

    phone_num_id = (
        metadata.get("phone_number_id")
        or (phone_record.provider_id if phone_record else None)
        or settings.WHATSAPP_PHONE_ID
    )
    outbound_id = await send_whatsapp_message(phone_num_id, sender_id, confirmed_reply)
    db.add(
        Message(
            lead_id=lead.id,
            sender_type="bot",
            content=confirmed_reply,
            external_id=outbound_id,
        )
    )
    return True


async def _prepare_message_context(
    db: AsyncSession,
    metadata: dict[str, Any],
    contacts: list[dict[str, Any]],
    message: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    external_id = message.get("id")
    if not isinstance(external_id, str) or not external_id.strip():
        logger.warning("Skipping Meta message without an external message ID")
        return "ignored_missing_message_id", {}

    sender_id = _digits_only(message.get("from"))
    text_body = _extract_text_body(message)
    _, reply_id, flow_answers = _extract_interactive_data(message)
    if not sender_id:
        logger.warning("Skipping Meta message without sender number id=%s", external_id)
        return "ignored_incomplete_message", {}
    if not text_body:
        logger.info(
            "Ignoring unsupported or empty Meta message type=%s id=%s",
            message.get("type"),
            external_id,
        )
        return "ignored_unsupported_type", {}

    contact_profile = ((contacts[0] or {}).get("profile") or {}) if contacts else {}
    sender_name = contact_profile.get("name") or "Guest"
    user, phone_record = await _resolve_tenant(db, metadata)
    if user is None:
        logger.warning(
            "Received message for unassigned number: %s",
            metadata.get("display_phone_number"),
        )
        return "ignored_unassigned_number", {}

    existing_id = await db.scalar(
        select(Message.id).where(Message.external_id == external_id).limit(1)
    )
    if existing_id:
        logger.warning("Ignoring duplicate Meta WhatsApp message id=%s", external_id)
        return "duplicate", {}

    agent = await db.scalar(select(AIAgent).where(AIAgent.user_id == user.id).limit(1))
    if agent is None or not agent.is_active:
        logger.info("AI agent disabled or missing for %s", metadata.get("display_phone_number"))
        return "agent_disabled", {}

    sender_tail = sender_id[-9:] if len(sender_id) >= 9 else sender_id
    lead = await db.scalar(
        select(Lead)
        .where(Lead.user_id == user.id, Lead.phone_number.contains(sender_tail))
        .limit(1)
    )
    if lead is None:
        lead = Lead(
            user_id=user.id,
            name=sender_name,
            phone_number=sender_id,
            source=LeadSource.WHATSAPP,
            status=LeadStatus.IN_PROGRESS,
            needs_followup=False,
        )
        db.add(lead)
        await db.flush()
    elif lead.status == LeadStatus.NEW:
        lead.status = LeadStatus.IN_PROGRESS
        lead.needs_followup = False
    _persist_ctwa_referral(lead, message)

    inbound_message = Message(
        lead_id=lead.id,
        sender_type="user",
        content=text_body,
        external_id=external_id,
    )
    db.add(inbound_message)
    await db.flush()

    if flow_answers:
        _apply_flow_answers(lead, flow_answers)
    if lead.diagnostic_question and not lead.diagnostic_answer:
        lead.diagnostic_answer = text_body
        logger.info("Captured micro-diagnosis answer for lead %s", lead.id)

    if await _confirm_booking_slot(
        db,
        user,
        lead,
        metadata,
        phone_record,
        sender_id,
        text_body,
        reply_id,
    ):
        return "slot_confirmed", {}
        from datetime import UTC, date, datetime, time

        from src.core.database.models import Appointment
        from src.modules.active_closing.lead_warming_service import match_booking_slot_reply

        proposed_slots = lead.extracted_state["proposed_slots"]
        matched_slot = match_booking_slot_reply(text_body, proposed_slots)
        if matched_slot:
            slot_date = date.fromisoformat(matched_slot["date"])
            slot_time = time.fromisoformat(matched_slot["time"])
            scheduled_dt = datetime.combine(slot_date, slot_time).replace(tzinfo=UTC)

            appt = Appointment(
                user_id=user.id,
                lead_id=lead.id,
                scheduled_at=scheduled_dt,
                status="CONFIRMED",
                service_name="פגישת ייעוץ / תיאום מהיר",
            )
            db.add(appt)
            lead.needs_followup = False
            lead.extracted_state.pop("proposed_slots", None)
            confirmed_reply = f"מעולה! הפגישה נקבעה בהצלחה ל-{matched_slot['label']}. מחכים לראותך!"

            phone_num_id = (
                metadata.get("phone_number_id")
                or (phone_record.provider_id if phone_record else None)
                or settings.WHATSAPP_PHONE_ID
            )
            outbound_id = await send_whatsapp_message(phone_num_id, sender_id, confirmed_reply)
            db.add(
                Message(
                    lead_id=lead.id,
                    sender_type="bot",
                    content=confirmed_reply,
                    external_id=outbound_id,
                )
            )
            await db.commit()
            return "slot_confirmed", {
                "user_id": user.id,
                "lead_id": lead.id,
                "appointment_id": appt.id,
            }

    if lead.bot_active is False:
        logger.info("Muted lead %s (human takeover); inbound message saved", sender_id)
        return "muted", {}

    inbound_turn_count = await db.scalar(
        select(func.count(Message.id)).where(
            Message.lead_id == lead.id,
            Message.sender_type == "user",
        )
    )
    if _turn_limit_reached(inbound_turn_count or 0):
        lead.bot_active = False
        lead.requires_human = True
        logger.warning("Automated-turn limit reached for lead %s; escalating to a human", lead.id)
        return "turn_limit_reached", {
            "phone_number_id": (
                metadata.get("phone_number_id")
                or (phone_record.provider_id if phone_record else None)
                or settings.WHATSAPP_PHONE_ID
            ),
            "sender_id": sender_id,
            "limit_reply": "העברתי את השיחה לנציג אנושי שיחזור אליך בהקדם.",
            "needs_human_escalation": True,
        }

    max_message_limit = (
        PRO_MESSAGE_LIMIT if user.plan_tier == PlanTier.PRO else STARTER_MESSAGE_LIMIT
    )
    reserved_message_count = await _reserve_ai_message_credit(
        db,
        user.id,
        max_message_limit,
    )
    if reserved_message_count is None:
        return "limit_exceeded", {
            "lead_id": lead.id,
            "user_id": user.id,
            "sender_id": sender_id,
            "phone_number_id": (
                metadata.get("phone_number_id")
                or (phone_record.provider_id if phone_record else None)
                or settings.WHATSAPP_PHONE_ID
            ),
            "limit_reply": "מערכת המענה האוטומטי מושבתת זמנית עקב הגעה למגבלת ההודעות החודשית.",
        }

    business_profile = await db.scalar(
        select(BusinessProfile).where(BusinessProfile.user_id == user.id).limit(1)
    )
    recent_messages = await db.scalars(
        select(Message)
        .where(Message.lead_id == lead.id, Message.id != inbound_message.id)
        .order_by(Message.created_at.desc())
        .limit(6)
    )
    history = [
        {"sender": recent.sender_type, "text": recent.content}
        for recent in reversed(recent_messages.all())
    ]

    b_type = (
        (business_profile.business_type if business_profile else None)
        or user.business_type
        or "General"
    )
    b_name = (
        (business_profile.business_name if business_profile else None)
        or user.business_name
        or "העסק שלנו"
    )
    prod_serv = business_profile.products_services if business_profile else None
    custom_inst = (
        business_profile.custom_instructions if business_profile else None
    ) or agent.system_prompt

    return "ready", {
        "external_id": external_id,
        "lead_id": lead.id,
        "user_id": user.id,
        "sender_id": sender_id,
        "phone_number_id": (
            metadata.get("phone_number_id")
            or (phone_record.provider_id if phone_record else None)
            or settings.WHATSAPP_PHONE_ID
        ),
        "tenant_id": str(user.id),
        "business_type": b_type,
        "business_name": b_name,
        "products_services": prod_serv,
        "custom_instructions": custom_inst,
        "lead_name": sender_name,
        "lead_source": str(lead.source.value if hasattr(lead.source, "value") else lead.source),
        "conversation_history": history,
        "latest_message": text_body,
    }


async def _process_single_message_inner(
    db: AsyncSession,
    metadata: dict[str, Any],
    contacts: list[dict[str, Any]],
    message: dict[str, Any],
    client: Any,
) -> str:
    try:
        async with db.begin():
            result, context = await _prepare_message_context(db, metadata, contacts, message)
    except IntegrityError:
        logger.warning("Concurrent duplicate Meta WhatsApp message id=%s", message.get("id"))
        return "duplicate"

    if context.get("tenant_id"):
        set_current_tenant_context(str(context["tenant_id"]))

    if result == "slot_confirmed":
        try:
            await _dispatch_meta_conversion(
                db,
                context["user_id"],
                context["lead_id"],
                "Schedule",
                f"appointment_{context['appointment_id']}",
            )
        except Exception as conversion_error:
            logger.error(
                "Meta CAPI Schedule dispatch failed (%s)",
                type(conversion_error).__name__,
            )
        return result

    if result in {"limit_exceeded", "turn_limit_reached"}:
        try:
            await send_whatsapp_message(
                context["phone_number_id"],
                context["sender_id"],
                context["limit_reply"],
            )
        except Exception:
            logger.exception("Meta API failed while sending message-limit notice")
            return "meta_send_failed"
        return result
    if result != "ready":
        return result

    # WhatsApp Burst Debounce Check (3.5s window using millisecond precision PX)
    try:
        import redis.asyncio as aioredis

        r_client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        debounce_key = f"wa_debounce:{context['tenant_id']}:{context['lead_id']}"
        is_burst = await r_client.set(debounce_key, "1", px=3500, nx=True)
        await r_client.close()
        if not is_burst:
            logger.info(
                f"🛡️ WhatsApp burst debounced for lead {context['lead_id']}; message coalesced."
            )
            return "debounced"
    except Exception as debounce_err:
        logger.warning(f"Debounce Redis check failed (proceeding): {debounce_err}")

    interactive_reply_payload: dict[str, Any] | None = None
    try:
        from src.core.ai.harness import agent_harness
        from src.modules.fast_response.conversation_memory import ConversationMemoryService

        memory = await ConversationMemoryService.get_lead_memory(
            db, context["tenant_id"], context["lead_id"]
        )

        # Ensure implicit read transaction on AsyncSession is closed before opening db.begin() write blocks
        await _safe_db_commit(db)

        ai_result = await agent_harness.execute_turn(
            tenant_id=context["tenant_id"],
            business_type=context["business_type"],
            business_name=context["business_name"],
            products_services=context["products_services"],
            custom_instructions=context["custom_instructions"],
            lead_name=context["lead_name"],
            lead_source=context["lead_source"],
            conversation_history=memory["recent_history"],
            latest_message=context["latest_message"],
            kb_version=1,
        )
        reply_text = ai_result.get("reply_text", "")
        qualification_score = ai_result.get("lead_qualification_score", 50)
        needs_human = ai_result.get("needs_human_escalation", False)
        intent = ai_result.get("lead_intent", "").upper()
        if (
            intent == "BOOKING"
            or "תור" in context["latest_message"]
            or "פגישה" in context["latest_message"]
        ):
            lead_obj = await db.get(Lead, context["lead_id"])
            if lead_obj and not (
                lead_obj.extracted_state and "proposed_slots" in lead_obj.extracted_state
            ):
                from src.modules.active_closing.lead_warming_service import (
                    build_booking_quick_replies,
                    calculate_two_concrete_slots,
                )
                from src.modules.integrations.adapters.whatsapp import (
                    build_interactive_buttons_payload,
                )

                slots = calculate_two_concrete_slots()
                lead_state = (
                    dict(lead_obj.extracted_state)
                    if isinstance(lead_obj.extracted_state, dict)
                    else {}
                )
                lead_state["proposed_slots"] = slots
                lead_obj.extracted_state = lead_state
                reply_text = "הנה שתי אפשרויות נוחות לקביעת פגישה. בחרו מועד או בקשו זמן אחר."
                interactive_reply_payload = build_interactive_buttons_payload(
                    reply_text,
                    build_booking_quick_replies(),
                )

    except Exception as ai_error:
        logger.error(
            "Agent Harness inference failed for inbound message id=%s (%s)",
            message.get("id"),
            type(ai_error).__name__,
        )
        await _rollback_before_credit_release(db)
        await _release_ai_message_credit(db, context["user_id"])
        return "gemini_failed"

    post_inference_result: str | None = None
    qualified = False
    try:
        async with db.begin():
            lead = await db.get(Lead, context["lead_id"])
            if lead is None:
                logger.error("Lead %s disappeared before response dispatch", context["lead_id"])
                post_inference_result = "lead_missing"
            elif lead.bot_active is False:
                logger.info(
                    "Human takeover began during inference for lead %s; suppressing reply",
                    lead.id,
                )
                post_inference_result = "muted_during_inference"
            else:
                lead.qualification_score = qualification_score
                qualified = lead.status == LeadStatus.QUALIFIED
                if needs_human:
                    lead.bot_active = False
                    lead.requires_human = True
                    logger.warning("Human handoff required for lead %s", lead.id)
    except Exception:
        logger.exception(
            "Failed to update qualification or escalation state for lead %s",
            context["lead_id"],
        )
        await _rollback_before_credit_release(db)
        await _release_ai_message_credit(db, context["user_id"])
        return "database_update_failed"
    if post_inference_result is not None:
        await _release_ai_message_credit(db, context["user_id"])
        return post_inference_result
    if qualified:
        try:
            await _dispatch_meta_conversion(
                db,
                context["user_id"],
                context["lead_id"],
                "Lead",
                f"qualified_{context['lead_id']}",
            )
        except Exception as conversion_error:
            logger.error(
                "Meta CAPI Lead dispatch failed (%s)",
                type(conversion_error).__name__,
            )

    try:
        if interactive_reply_payload:
            outbound_id = await _send_whatsapp_payload(
                context["phone_number_id"],
                context["sender_id"],
                interactive_reply_payload,
            )
        else:
            outbound_id = await send_whatsapp_message(
                context["phone_number_id"],
                context["sender_id"],
                reply_text,
            )
    except Exception:
        logger.exception("Meta Graph API send failed for inbound message id=%s", message.get("id"))
        try:
            async with db.begin():
                db.add(
                    WebhookDLQ(
                        provider=WebhookProvider.META,
                        payload={
                            "kind": "delivery_reply",
                            "phone_number_id": context["phone_number_id"],
                            "recipient_phone": context["sender_id"],
                            "reply_text": reply_text,
                            "lead_id": str(context["lead_id"]),
                            "user_id": str(context["user_id"]),
                        },
                        error_reason="Transient WhatsApp delivery failure",
                    )
                )
        except Exception:
            logger.exception("Failed to enqueue WhatsApp delivery retry")
            await _rollback_before_credit_release(db)
            await _release_ai_message_credit(db, context["user_id"])
        return "meta_send_failed"

    try:
        async with db.begin():
            db.add(
                Message(
                    lead_id=context["lead_id"],
                    sender_type="bot",
                    content=reply_text,
                    external_id=outbound_id,
                )
            )
    except Exception:
        logger.exception("Meta sent reply but database sync failed for lead %s", context["lead_id"])
        return "database_sync_failed"

    logger.info(
        "WhatsApp reply sent for lead %s (outbound_id=%s)",
        context["lead_id"],
        outbound_id,
    )
    return "ai_replied"


async def _process_single_message(
    db: AsyncSession,
    metadata: dict[str, Any],
    contacts: list[dict[str, Any]],
    message: dict[str, Any],
    client: Any,
) -> str:
    tenant_token = set_current_tenant_context(None)
    try:
        return await _process_single_message_inner(db, metadata, contacts, message, client)
    finally:
        reset_current_tenant_context(tenant_token)


async def process_whatsapp_message(payload: dict[str, Any]) -> None:
    """Process a Meta webhook payload asynchronously after HTTP acknowledgment."""
    if payload.get("object") != "whatsapp_business_account":
        logger.info("Ignoring Meta webhook object type: %s", payload.get("object"))
        return

    try:
        async with _create_gemini_client().aio as client, AsyncSessionLocal() as db:
            for entry in payload.get("entry", []):
                for change in entry.get("changes", []):
                    try:
                        value = change["value"]
                        metadata = value.get("metadata", {})
                        messages = value.get("messages", [])
                        contacts = value.get("contacts", [])
                    except (AttributeError, KeyError, TypeError):
                        logger.exception("Skipping malformed Meta webhook change")
                        continue

                    for message in messages:
                        try:
                            await _process_single_message(
                                db,
                                metadata,
                                contacts,
                                message,
                                client,
                            )
                        except Exception:
                            logger.exception("Unhandled WhatsApp message processing failure")
                            await db.rollback()
    except Exception:
        logger.exception("WhatsApp background pipeline failed")
