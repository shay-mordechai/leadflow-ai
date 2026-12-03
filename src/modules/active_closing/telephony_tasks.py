import asyncio
import logging
import os
import tempfile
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
from src.core.database.models import CallAnalysis
from src.core.database.session import SessionLocal
from src.core.security.pii import mask_phone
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

    except ValueError as exc:
        # Non-transient validation or security error; do not retry.
        logger.error("Aborting post-call task for call_sid=%s: %s", call_sid, exc)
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
    try:
        db.execute(text("SET LOCAL app.current_tenant_id = :tid"), {"tid": tenant_id})
        record = db.query(CallAnalysis).filter(CallAnalysis.call_sid == call_sid).first()
        if record:
            record.status = new_status
            db.commit()
    except Exception as exc:
        db.rollback()
        logger.warning("Failed to update CallAnalysis status for call_sid=%s: %s", call_sid, exc)
    finally:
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
        message_text = (
            f"שלום! בהמשך לשיחתנו על {topic or 'נושא השיחה'}, הנה תשובה לשאלתך:\n\n{answer}"
        )
        success = whatsapp_adapter.send_message(to_phone=to_phone, text=message_text)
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
