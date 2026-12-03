import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field, StrictStr, ValidationError
from sqlalchemy import text
from sqlalchemy.orm import Session

from src.core.database.models import PhoneNumber
from src.core.database.session import get_db
from src.core.security.idempotency import check_and_claim_idempotency
from src.core.security.pii import mask_phone
from src.modules.active_closing.telephony_tasks import process_post_call_recording
from src.modules.integrations.webhooks.twilio import validate_twilio_signature

router = APIRouter(prefix="/api/v1/webhooks/telephony", tags=["Webhooks - Telephony"])
logger = logging.getLogger("TelephonyWebhook")


class PostCallWebhookPayload(BaseModel):
    """Validated payload for incoming post-call telephony webhooks."""

    model_config = ConfigDict(extra="forbid")

    call_sid: StrictStr = Field(max_length=100)
    from_number: StrictStr = Field(max_length=30)
    to_number: StrictStr = Field(max_length=30)
    recording_url: StrictStr = Field(max_length=500)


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
