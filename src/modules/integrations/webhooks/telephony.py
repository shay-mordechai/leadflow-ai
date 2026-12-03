import logging
import re

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field, StrictStr, ValidationError
from redis.asyncio import Redis, from_url
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.database.models import PhoneNumber
from src.core.database.session import get_db
from src.core.security.idempotency import check_and_claim_idempotency
from src.core.security.pii import mask_phone
from src.core.security.validation import normalize_e164
from src.modules.active_closing.telephony_tasks import (
    dispatch_missed_call_recovery,
    process_post_call_recording,
)
from src.modules.integrations.webhooks.twilio import validate_twilio_signature

router = APIRouter(prefix="/api/v1/webhooks/telephony", tags=["Webhooks - Telephony"])
logger = logging.getLogger("TelephonyWebhook")
call_status_redis_client: Redis = from_url(settings.REDIS_URL, decode_responses=True)
_MISSED_CALL_STATUSES = frozenset({"no-answer", "busy", "canceled"})
_MISSED_CALL_IDEMPOTENCY_TTL_SECONDS = 24 * 60 * 60


class PostCallWebhookPayload(BaseModel):
    """Validated payload for incoming post-call telephony webhooks."""

    model_config = ConfigDict(extra="forbid")

    call_sid: StrictStr = Field(max_length=100)
    from_number: StrictStr = Field(max_length=30)
    to_number: StrictStr = Field(max_length=30)
    recording_url: StrictStr = Field(max_length=500)


class CallStatusWebhookPayload(BaseModel):
    """Validated payload for Twilio call-status callbacks."""

    model_config = ConfigDict(extra="forbid")

    call_sid: StrictStr = Field(min_length=1, max_length=100)
    from_number: StrictStr = Field(min_length=1, max_length=32)
    to_number: StrictStr = Field(min_length=1, max_length=32)
    call_status: StrictStr = Field(min_length=1, max_length=32)
    direction: StrictStr = Field(default="", max_length=32)


async def parse_post_call_payload(request: Request) -> PostCallWebhookPayload:
    """Normalize either JSON or Twilio form-encoded webhook bodies into PostCallWebhookPayload."""
    content_type = request.headers.get("content-type", "").lower()
    if "application/x-www-form-urlencoded" in content_type or "multipart/form-data" in content_type:
        form = await request.form()
        raw = {
            "call_sid": form.get("CallSid") or form.get("call_sid"),
            "from_number": form.get("From") or form.get("from_number"),
            "to_number": form.get("To") or form.get("to_number"),
            "recording_url": form.get("RecordingUrl") or form.get("recording_url"),
        }
    else:
        raw = await request.json()

    try:
        return PostCallWebhookPayload.model_validate(raw)
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=exc.errors(),
        ) from exc


async def parse_call_status_payload(request: Request) -> CallStatusWebhookPayload:
    """Normalize JSON or Twilio form-encoded call-status payloads."""
    content_type = request.headers.get("content-type", "").lower()
    if "application/x-www-form-urlencoded" in content_type or "multipart/form-data" in content_type:
        form = await request.form()
        raw = {
            "call_sid": form.get("CallSid") or form.get("call_sid"),
            "from_number": form.get("From") or form.get("from_number"),
            "to_number": form.get("To") or form.get("to_number"),
            "call_status": form.get("CallStatus") or form.get("call_status"),
            "direction": form.get("Direction") or form.get("direction") or "",
        }
    else:
        try:
            body = await request.json()
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid call-status payload",
            ) from exc
        raw = (
            {
                "call_sid": body.get("CallSid") or body.get("call_sid"),
                "from_number": body.get("From") or body.get("from_number"),
                "to_number": body.get("To") or body.get("to_number"),
                "call_status": body.get("CallStatus") or body.get("call_status"),
                "direction": body.get("Direction") or body.get("direction") or "",
            }
            if isinstance(body, dict)
            else body
        )

    try:
        return CallStatusWebhookPayload.model_validate(raw)
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid call-status payload",
        ) from exc


async def validate_call_status_twilio_signature(request: Request) -> bool:
    """Require a configured Twilio secret and validate this webhook's signature."""
    if not settings.TWILIO_AUTH_TOKEN or not request.headers.get("X-Twilio-Signature"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Twilio Signature Required",
        )
    return await validate_twilio_signature(request)


def _normalize_strict_e164(phone_number: str) -> str:
    """Normalize a phone number and reject values outside E.164-compatible input."""
    raw_phone = phone_number.strip()
    if not re.fullmatch(r"[+0-9\s().-]{5,32}", raw_phone):
        return ""
    normalized = normalize_e164(raw_phone)
    if not re.fullmatch(r"\+[1-9]\d{1,14}", normalized):
        return ""
    return normalized


def _resolve_phone_owner(db: Session, phone_number: str) -> str | None:
    """Resolve the tenant associated with a registered inbound telephony number."""
    is_postgresql = db.bind is not None and db.bind.dialect.name == "postgresql"
    if is_postgresql:
        db.execute(text("SELECT set_config('app.rls_bypass', 'on', true)"))
    try:
        phone_record = (
            db.query(PhoneNumber)
            .filter(PhoneNumber.number == phone_number, PhoneNumber.is_active.is_(True))
            .first()
        )
        return str(phone_record.owner_id) if phone_record and phone_record.owner_id else None
    finally:
        if is_postgresql:
            db.execute(text("SELECT set_config('app.rls_bypass', 'off', true)"))


@router.post("/call-status", status_code=status.HTTP_200_OK)
async def receive_call_status_webhook(
    _: bool = Depends(validate_call_status_twilio_signature),
    payload: CallStatusWebhookPayload = Depends(parse_call_status_payload),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Queue an immediate WhatsApp recovery for unanswered inbound calls."""
    if (
        payload.direction.casefold() != "inbound"
        or payload.call_status.casefold() not in _MISSED_CALL_STATUSES
    ):
        return {"status": "ignored"}

    caller_number = _normalize_strict_e164(payload.from_number)
    business_number = _normalize_strict_e164(payload.to_number)
    if not caller_number or not business_number:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid phone number format",
        )

    tenant_id = _resolve_phone_owner(db, business_number)
    if tenant_id is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Business phone number not registered",
        )

    idempotency_key = f"webhook:idempotency:telephony:call-status:{payload.call_sid}"
    try:
        is_new = await call_status_redis_client.set(
            idempotency_key,
            "1",
            ex=_MISSED_CALL_IDEMPOTENCY_TTL_SECONDS,
            nx=True,
        )
    except RedisError as exc:
        logger.error("Call-status idempotency backend unavailable (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Call-status idempotency service unavailable",
        ) from exc

    if not is_new:
        logger.info("Ignored duplicate missed-call callback call_sid=%s", payload.call_sid)
        return {"status": "accepted", "deduplicated": "true"}

    try:
        dispatch_missed_call_recovery.apply_async(
            args=[tenant_id, caller_number, payload.call_sid],
            queue="realtime_chat",
            priority=0,
        )
    except Exception as exc:
        try:
            await call_status_redis_client.delete(idempotency_key)
        except RedisError as redis_exc:
            logger.error(
                "Could not release missed-call idempotency claim (%s)",
                type(redis_exc).__name__,
            )
        logger.error("Missed-call task dispatch failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Missed-call recovery dispatch unavailable",
        ) from exc

    logger.info(
        "Queued missed-call recovery for call_sid=%s, caller=%s",
        payload.call_sid,
        mask_phone(caller_number),
    )
    return {"status": "accepted"}


@router.post("/post-call", status_code=status.HTTP_200_OK)
def receive_post_call_webhook(
    _: bool = Depends(validate_twilio_signature),
    payload: PostCallWebhookPayload = Depends(parse_post_call_payload),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """
    Inbound post-call webhook endpoint:
    1. Validates cryptographic signature (fail-closed).
    2. Enforces call_sid idempotency via Redis.
    3. Resolves tenant from called business number (to_number).
    4. Enqueues async Celery transcription & AI analysis task.
    """
    logger.info(
        "Received post-call webhook for call_sid=%s, to=%s",
        payload.call_sid,
        mask_phone(payload.to_number),
    )

    # 1. Idempotency check by call_sid
    is_new = check_and_claim_idempotency(
        provider="telephony",
        message_id=payload.call_sid,
        ttl_seconds=86400,
    )
    if not is_new:
        logger.info("Ignored duplicate post-call webhook for call_sid=%s", payload.call_sid)
        return {"status": "accepted", "deduplicated": "true"}

    # 2. Tenant resolution from to_number
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT set_config('app.rls_bypass', 'on', true)"))

    phone_record = (
        db.query(PhoneNumber)
        .filter(PhoneNumber.number == payload.to_number, PhoneNumber.is_active.is_(True))
        .first()
    )

    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT set_config('app.rls_bypass', 'off', true)"))

    if not phone_record or not phone_record.owner_id:
        logger.warning(
            "Unknown or inactive business phone number received in post-call webhook: %s",
            mask_phone(payload.to_number),
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Business phone number not registered",
        )

    tenant_id = str(phone_record.owner_id)

    # 3. Enqueue Celery task
    process_post_call_recording.delay(
        tenant_id=tenant_id,
        call_sid=payload.call_sid,
        from_number=payload.from_number,
        to_number=payload.to_number,
        recording_url=payload.recording_url,
    )

    logger.info(
        "Enqueued post-call processing task for tenant=%s, call_sid=%s",
        tenant_id,
        payload.call_sid,
    )
    return {"status": "accepted"}
