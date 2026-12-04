# src/routers/leads.py
import hashlib
import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from uuid import UUID

import redis
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Query,
    Request,
    Response,
    status,
)
from pydantic import BaseModel, EmailStr, Field

# Security: Rate Limiting
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy import text, update
from sqlalchemy.orm import Session, selectinload

# FIXED: Added 'Message' to imports for Manual Message logging
from src.core.config import settings
from src.core.database.models import (
    Appointment,
    AuditLog,
    Lead,
    LeadStatus,
    Message,
    PendingApproval,
    SubscriptionStatus,
    TeamMember,
    User,
    WebhookDLQ,
    WebhookProvider,
)
from src.core.database.session import (
    SessionLocal,
    get_db,
    reset_current_tenant_context,
    set_current_tenant_context,
)
from src.core.security.dependencies import get_current_user
from src.core.security.validation import normalize_e164
from src.modules.integrations.adapters.whatsapp import whatsapp_adapter

# Initialize Router
router = APIRouter(tags=["Leads Management"])
logger = logging.getLogger(__name__)

# Security: Get Limiter instance from main app state or create new
limiter = Limiter(key_func=get_remote_address)


def _assign_round_robin_agent_id(db: Session, tenant_id: UUID | str) -> UUID | None:
    """Choose an active agent using an atomic per-tenant Redis counter."""
    agent_ids = [
        row[0]
        for row in (
            db.query(TeamMember.id)
            .filter(
                TeamMember.tenant_id == tenant_id,
                TeamMember.is_active.is_(True),
            )
            .order_by(TeamMember.id)
            .all()
        )
    ]
    if not agent_ids:
        return None

    client = redis.from_url(settings.REDIS_URL, decode_responses=True)
    try:
        position = client.incr(f"team-inbox:{tenant_id}:round-robin") - 1
        return agent_ids[position % len(agent_ids)]
    finally:
        client.close()


# --- Schemas ---


class PagixLead(BaseModel):
    """
    Schema for incoming webhook data.
    Security: Strict length checks to prevent buffer overflows/DB spam.
    """

    name: str = Field(..., min_length=2, max_length=100, description="Lead's full name")
    phone: str = Field(..., min_length=9, max_length=20, description="Lead's phone number")
    email: EmailStr | None = None
    source: str = Field(default="LANDING_PAGE", max_length=50)
    idempotency_key: str | None = Field(
        None, description="Unique event ID from Zapier/Make to prevent duplicates"
    )


class LeadResponse(BaseModel):
    id: UUID
    name: str
    phone_number: str
    email: str | None = None
    status: str
    source: str
    bot_active: bool = True
    summary_text: str | None = None
    suggested_reply: str | None = None
    ai_rating: int | None = None
    ai_feedback_note: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


# NEW: Schemas for Human Takeover
class ManualMessageRequest(BaseModel):
    content: str = Field(..., min_length=1, description="Text content of the manual message")


class BotStatusRequest(BaseModel):
    model_config = {"extra": "forbid"}

    bot_active: bool = Field(..., description="True to enable AI, False to mute (Human Takeover)")


# --- Routes ---


@router.get("/", response_model=list[LeadResponse])
@limiter.limit("60/minute")
async def get_my_leads(
    request: Request,
    response: Response,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    SECURE ENDPOINT: Returns leads ONLY for the logged-in user.
    Uses Eager Loading to prevent N+1 Database query loops.
    Enforces 24-hour payment grace period and dynamic DLP tagging (X-Data-TTL: 1).
    """
    if current_user.subscription_status == SubscriptionStatus.PAST_DUE:
        if current_user.grace_period_ends_at:
            now = datetime.now(UTC)
            grace_end = current_user.grace_period_ends_at
            if grace_end.tzinfo is None:
                grace_end = grace_end.replace(tzinfo=UTC)

            if now < grace_end:
                remaining_seconds = int((grace_end - now).total_seconds())
                response.headers["X-Subscription-Alert"] = "grace_period_active"
                response.headers["X-Grace-Period-Remaining"] = str(remaining_seconds)
            else:
                response.headers["X-Data-TTL"] = "1"
        else:
            response.headers["X-Data-TTL"] = "1"

    leads = (
        db.query(Lead)
        .filter(Lead.user_id == current_user.id)
        .options(selectinload(Lead.tags))  # Eager load tags
        .options(selectinload(Lead.messages))  # Eager load messages
        .order_by(Lead.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return leads


# --- HUMAN TAKEOVER ENDPOINTS ---


@router.patch("/{lead_id}/bot-status")
@limiter.limit("30/minute")
async def toggle_bot_status(
    request: Request,
    lead_id: UUID,
    data: BotStatusRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    SECURE ENDPOINT: Toggles the AI bot on/off for a specific lead.
    When off, the bot will not respond to incoming WhatsApp messages.
    """
    lead = db.query(Lead).filter(Lead.id == lead_id, Lead.user_id == current_user.id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")

    lead.bot_active = data.bot_active
    # If the bot is turned back on, we remove the "requires human" flag
    if data.bot_active:
        lead.requires_human = False

    db.commit()

    status_msg = "פעיל" if data.bot_active else "מושתק (Human Takeover)"
    logger.info(
        f"Bot status for Lead {lead_id} changed to {data.bot_active} by {current_user.email}"
    )
    return {
        "success": True,
        "bot_active": lead.bot_active,
        "message": f"הבוט כעת {status_msg}",
    }


class LeadStatusUpdateRequest(BaseModel):
    """Schema for updating a lead's funnel stage (including phone call and closed deal)."""

    status: LeadStatus


@router.patch("/{lead_id}/status")
@limiter.limit("60/minute")
async def update_lead_funnel_status(
    request: Request,
    lead_id: UUID,
    data: LeadStatusUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Update the conversion funnel stage of a tenant's lead (e.g., CONTACTED_PHONE, CLOSED_WON)
    and record an audit trail entry.
    """
    from src.core.monitoring.telemetry import emit_event

    lead = db.query(Lead).filter(Lead.id == lead_id, Lead.user_id == current_user.id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")

    previous_status = lead.status.value if hasattr(lead.status, "value") else str(lead.status)
    lead.status = data.status
    db.commit()

    client_ip = request.client.host if request.client else None
    emit_event(
        actor_id=str(current_user.id),
        tenant_id=str(current_user.id),
        action="lead.status_updated",
        severity="INFO",
        ip_address=client_ip,
        details={
            "lead_id": str(lead.id),
            "previous_status": previous_status,
            "new_status": data.status.value,
            "actor_email": current_user.email,
        },
        db=db,
    )
    db.commit()

    return {
        "success": True,
        "lead_id": str(lead.id),
        "status": data.status.value,
    }


@router.post("/{lead_id}/send-message")
@limiter.limit("30/minute")
async def send_manual_message(
    request: Request,
    lead_id: UUID,
    data: ManualMessageRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    SECURE ENDPOINT: Sends a manual WhatsApp message to the lead.
    Automatically disables the bot for this lead to prevent AI interference.
    """
    lead = db.query(Lead).filter(Lead.id == lead_id, Lead.user_id == current_user.id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")

    try:
        # 1. Clean the phone number and send via WhatsApp Adapter
        clean_phone = "".join(filter(str.isdigit, lead.phone_number))
        success = whatsapp_adapter.send_message(to_phone=clean_phone, text=data.content)

        if not success:
            raise Exception("Communication provider returned failure")

        # 2. Log the manual message in the database as 'human'
        new_msg = Message(lead_id=lead.id, sender_type="human", content=data.content)
        db.add(new_msg)

        # 3. Disable the bot automatically (Human Takeover)
        lead.bot_active = False
        lead.requires_human = False

        db.commit()
        logger.info(f"👤 Manual message sent to {clean_phone} by {current_user.email}. Bot muted.")

        return {"success": True, "message": "הודעה נשלחה בהצלחה והבוט הושתק."}

    except Exception as e:
        db.rollback()
        logger.error(f"Failed to send manual message: {e}")
        raise HTTPException(status_code=500, detail="שגיאה בשליחת הודעה. ייתכן ואין לך מספר מחובר.")


# --- OTHER ENDPOINTS (Feedback & Webhooks) ---


async def _send_welcome_whatsapp_background(lead_id: UUID, phone: str, name: str, user_id: UUID):
    db = SessionLocal()
    tenant_token = set_current_tenant_context(str(user_id))
    try:
        target_user = db.query(User).filter(User.id == user_id).first()
        clean_phone = normalize_e164(phone)
        biz_name = getattr(target_user, "business_name", "העסק שלנו") or "העסק שלנו"
        success = whatsapp_adapter.send_proactive_lead_welcome(
            to_phone=clean_phone,
            lead_name=name,
            business_name=biz_name,
        )
        if success:
            logger.info(
                "Speed-to-Lead: Proactive welcome dispatched for lead_id=%s",
                lead_id,
            )
            from src.modules.active_closing.followup_tasks import (
                trigger_pre_call_micro_diagnosis_task,
            )

            trigger_pre_call_micro_diagnosis_task.delay(str(user_id), str(lead_id))
    except Exception as wa_err:
        logger.error(f"WhatsApp outreach background failed for lead {lead_id}: {wa_err}")
    finally:
        reset_current_tenant_context(tenant_token)
        db.close()


@router.post("/webhook/{user_id}", status_code=status.HTTP_200_OK)
@limiter.limit("10/minute")
async def receive_external_lead(
    request: Request,
    user_id: str,
    lead_data: PagixLead,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    raw_payload = {}
    tenant_token = None
    try:
        raw_payload = await request.json()
    except Exception:
        pass

    try:
        try:
            tenant_id = uuid.UUID(user_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid User ID format")

        tenant_id_str = str(tenant_id)
        tenant_token = set_current_tenant_context(tenant_id_str)
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            db.execute(
                text("SELECT set_config('app.current_tenant_id', :tid, true)"),
                {"tid": tenant_id_str},
            )

        target_user = db.query(User).filter(User.id == tenant_id).first()
        if not target_user:
            logger.warning(f"Webhook failed: User ID {user_id} not found.")
            raise HTTPException(status_code=404, detail="Target user not found")

        normalized_phone = normalize_e164(lead_data.phone)
        if not normalized_phone:
            raise HTTPException(status_code=400, detail="Invalid phone number format")

        if lead_data.idempotency_key:
            idemp_key = lead_data.idempotency_key
        else:
            raw_key = (
                f"{normalized_phone}-{lead_data.source}-{datetime.now(UTC).strftime('%Y-%m-%d')}"
            )
            idemp_key = hashlib.sha256(raw_key.encode()).hexdigest()

        existing_lead = (
            db.query(Lead)
            .filter(Lead.user_id == target_user.id, Lead.idempotency_key == idemp_key)
            .first()
        )

        if existing_lead:
            logger.info(f"🛡️ Idempotency Shield: Caught duplicate lead {lead_data.phone}.")
            return {
                "status": "success",
                "message": "Lead already processed",
                "lead_id": str(existing_lead.id),
            }

        safe_source = lead_data.source.upper() if lead_data.source else "LANDING_PAGE"
        assigned_agent_id = _assign_round_robin_agent_id(db, target_user.id)
        new_lead = Lead(
            user_id=target_user.id,
            assigned_agent_id=assigned_agent_id,
            name=lead_data.name,
            phone_number=normalized_phone,
            email=lead_data.email,
            source=safe_source,
            status=LeadStatus.NEW,
            idempotency_key=idemp_key,
        )
        db.add(new_lead)
        db.commit()
        logger.info(
            f"✅ New Lead Saved via Webhook: {lead_data.name} for User: {target_user.email}"
        )

        background_tasks.add_task(
            _send_welcome_whatsapp_background,
            lead_id=new_lead.id,
            phone=lead_data.phone,
            name=lead_data.name,
            user_id=target_user.id,
        )

        return {"status": "success", "lead_id": str(new_lead.id)}

    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error processing webhook: {e!s}")
        try:
            fallback_payload = (
                raw_payload
                if raw_payload
                else (lead_data.model_dump(mode="json") if lead_data else {"raw": "Unknown"})
            )
            dlq_entry = WebhookDLQ(
                provider=WebhookProvider.CUSTOM,
                payload=fallback_payload,
                error_reason=str(e),
            )
            db.add(dlq_entry)
            db.commit()
        except Exception as dlq_err:
            logger.critical(f"🔥 FATAL: Could not save failed webhook to DLQ. Error: {dlq_err!s}")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error processing lead.",
        )
    finally:
        if tenant_token is not None:
            reset_current_tenant_context(tenant_token)


# --- Feedback Endpoint (Phase 2) ---
class LeadFeedbackRequest(BaseModel):
    rating: int = Field(..., description="1 for positive feedback, -1 for negative feedback")
    note: str | None = Field(default=None, max_length=500, description="Optional feedback note")


@router.post("/{lead_id}/feedback", status_code=status.HTTP_200_OK)
@limiter.limit("30/minute")
async def submit_lead_ai_feedback(
    request: Request,
    lead_id: UUID,
    feedback: LeadFeedbackRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Submits feedback (thumbs up/down) for AI responses on a tenant's lead.
    Enforces strict multi-tenant isolation by filtering exclusively by current_user.id.
    """
    if feedback.rating not in (1, -1):
        raise HTTPException(status_code=400, detail="Rating must be 1 or -1")

    lead = db.query(Lead).filter(Lead.id == lead_id, Lead.user_id == current_user.id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")

    lead.ai_rating = feedback.rating
    lead.ai_feedback_note = feedback.note
    db.commit()

    logger.info(
        f"📝 AI Feedback recorded for lead {lead_id} (rating: {feedback.rating}) by tenant {current_user.email}"
    )
    return {"status": "success", "message": "Feedback recorded successfully"}


@router.get("/{lead_id}/pre-call-brief")
@limiter.limit("30/minute")
async def get_lead_pre_call_brief(
    request: Request,
    response: Response,
    lead_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Returns a 10-second pre-call brief for the business owner synthesized from RAG and lead diagnostics.
    """
    response.headers["X-Data-TTL"] = "1"
    lead = db.query(Lead).filter(Lead.id == lead_id, Lead.user_id == current_user.id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")

    from src.modules.active_closing.lead_warming_service import generate_pre_call_brief

    brief = await generate_pre_call_brief(db, str(current_user.id), str(lead_id))
    return brief


# --- HITL Approval Endpoints (Phase 3) ---
class PendingApprovalResponse(BaseModel):
    id: UUID
    lead_id: UUID
    action_type: str
    draft_reply: str
    action_payload: dict[str, Any] | None = None
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ApprovalDecisionRequest(BaseModel):
    decision: Literal["APPROVE", "REJECT", "EDIT"] = Field(
        ..., description="Decision: APPROVE, REJECT, or EDIT"
    )
    edited_reply: str | None = Field(
        default=None, max_length=600, description="Optional edited reply text if EDIT"
    )


@router.get("/approvals", response_model=list[PendingApprovalResponse])
@limiter.limit("60/minute")
async def get_pending_approvals(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Returns all pending HITL approval items for the logged-in tenant.
    Enforces strict multi-tenant isolation by filtering exclusively by current_user.id.
    """
    response.headers["X-Data-TTL"] = "1"
    approvals = (
        db.query(PendingApproval)
        .filter(PendingApproval.user_id == current_user.id, PendingApproval.status == "PENDING")
        .order_by(PendingApproval.created_at.desc())
        .all()
    )
    return approvals


@router.post("/approvals/{approval_id}/decision", status_code=status.HTTP_200_OK)
@limiter.limit("30/minute")
async def resolve_pending_approval(
    request: Request,
    approval_id: UUID,
    decision_req: ApprovalDecisionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Resolves a pending HITL approval item (APPROVE, REJECT, or EDIT).
    Enforces strict multi-tenant isolation.
    """
    approval = (
        db.query(PendingApproval)
        .filter(
            PendingApproval.id == approval_id,
            PendingApproval.user_id == current_user.id,
        )
        .first()
    )
    if not approval:
        raise HTTPException(status_code=404, detail="Pending approval not found")

    now = datetime.now(UTC)
    final_text = (
        decision_req.edited_reply
        if decision_req.decision == "EDIT" and decision_req.edited_reply
        else approval.draft_reply
    )

    new_status = "APPROVED"
    if decision_req.decision == "APPROVE":
        new_status = "APPROVED"
    elif decision_req.decision == "EDIT":
        new_status = "EDITED"
    elif decision_req.decision == "REJECT":
        new_status = "REJECTED"
    else:
        raise HTTPException(status_code=400, detail="Invalid decision type")

    # Atomic conditional claim; the RETURNING result is the durable proof that this
    # request won the concurrent-resolution race.
    stmt = (
        update(PendingApproval)
        .where(
            PendingApproval.id == approval_id,
            PendingApproval.user_id == current_user.id,
            PendingApproval.status == "PENDING",
        )
        .values(
            status=new_status,
            resolved_at=now,
            draft_reply=final_text,
        )
        .returning(PendingApproval.id)
    )
    res = db.execute(stmt)
    if res.fetchone() is None:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="Approval request was already resolved concurrently"
        )

    # Update Lead state if approved or edited
    lead = (
        db.query(Lead).filter(Lead.id == approval.lead_id, Lead.user_id == current_user.id).first()
    )
    if lead:
        if decision_req.decision in ("APPROVE", "EDIT"):
            lead.requires_human = False
            lead.bot_active = True

            dispatch_succeeded = False
            if approval.action_type == "BOOK_APPOINTMENT" and approval.action_payload:
                payload = approval.action_payload
                try:
                    scheduled_at = datetime.strptime(
                        f"{payload.get('date')} {payload.get('time')}",
                        "%Y-%m-%d %H:%M",
                    ).replace(tzinfo=UTC)
                    db.add(
                        Appointment(
                            user_id=current_user.id,
                            lead_id=lead.id,
                            scheduled_at=scheduled_at,
                            status="CONFIRMED",
                            service_name=payload.get("service"),
                            notes=final_text,
                        )
                    )
                    dispatch_succeeded = True
                except (TypeError, ValueError) as exc:
                    logger.warning(
                        "Invalid approved booking payload for approval %s: %s", approval_id, exc
                    )

            try:
                if lead.phone_number:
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
                    if latest_inbound is not None:
                        dispatch_succeeded = whatsapp_adapter.send_message(
                            lead.phone_number, final_text
                        )
                    else:
                        template_name = settings.WHATSAPP_WELCOME_TEMPLATE or "lead_welcome_he"
                        dispatch_succeeded = whatsapp_adapter.send_template_message(
                            to_phone=lead.phone_number,
                            template_name=template_name,
                            language_code="he",
                            body_params=[
                                lead.name or "יקר/ה",
                                current_user.business_name or "העסק שלנו",
                            ],
                        )
            except Exception as wa_err:
                logger.warning(f"Failed to dispatch approved WhatsApp message: {wa_err}")
            db.add(
                Message(
                    lead_id=lead.id,
                    sender_type="bot",
                    content=final_text,
                )
            )
            if not dispatch_succeeded:
                logger.warning(
                    "Approved HITL action dispatch skipped or failed for lead=%s", lead.id
                )

    db.add(
        AuditLog(
            user_id=str(current_user.id),
            action=f"HITL_APPROVAL_{decision_req.decision}",
            details={"approval_id": str(approval_id), "lead_id": str(approval.lead_id)},
        )
    )
    db.commit()

    logger.info(
        f"✅ HITL Approval {approval_id} resolved as {decision_req.decision} by tenant {current_user.email}"
    )
    return {"status": "success", "decision": decision_req.decision, "resolved_at": now.isoformat()}
