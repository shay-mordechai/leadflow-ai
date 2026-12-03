# src/routers/webhooks/marketing.py
import hmac
import logging
import uuid
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.database.models import BusinessProfile, Lead, LeadSource, LeadStatus, User
from src.core.database.session import (
    get_db,
    reset_current_tenant_context,
    set_current_tenant_context,
)
from src.modules.integrations.adapters.whatsapp import whatsapp_adapter

router = APIRouter(
    tags=["Marketing & Landing Page Webhooks"],
    responses={404: {"description": "Not found"}},
)

logger = logging.getLogger(__name__)


class IncomingLeadPayload(BaseModel):
    name: str | None = Field(None, description="Full name of the lead")
    full_name: str | None = Field(None, description="Alternative name field")
    phone_number: str | None = Field(None, description="Phone number of the lead")
    phone: str | None = Field(None, description="Alternative phone field")
    email: str | None = Field(None, description="Email address")
    campaign_name: str | None = Field(None, description="Name of the marketing campaign")
    campaign: str | None = Field(None, description="Alternative campaign field")
    notes: str | None = Field(None, description="Notes or message")
    custom_fields: dict[str, Any] | None = Field(
        default_factory=dict,
        description="Additional custom data",
    )


def clean_phone_number(phone: str | None) -> str:
    if not phone:
        return ""
    cleaned = "".join(c for c in phone if c.isdigit() or c == "+")
    if cleaned.startswith("0") and len(cleaned) == 10:
        cleaned = "+972" + cleaned[1:]
    elif (
        cleaned.startswith("972")
        and not cleaned.startswith("+")
        or not cleaned.startswith("+")
        and cleaned
    ):
        cleaned = "+" + cleaned
    return cleaned


@router.post("/api/v1/webhooks/leads/{tenant_slug_or_id}", status_code=status.HTTP_201_CREATED)
async def receive_universal_landing_page_lead(
    tenant_slug_or_id: str,
    payload: IncomingLeadPayload,
    request: Request,
    background_tasks: BackgroundTasks,
    x_webhook_key: str | None = Header(None, alias="X-Webhook-Key"),
    authorization: str | None = Header(None, alias="Authorization"),
    x_marketing_api_key: str | None = Header(None, alias="X-Marketing-Api-Key"),
    db: Session = Depends(get_db),
):
    tenant = None
    try:
        parsed_uuid = uuid.UUID(tenant_slug_or_id)
        tenant = db.query(User).filter(User.id == parsed_uuid).first()
        if not tenant:
            profile = db.query(BusinessProfile).filter(BusinessProfile.id == parsed_uuid).first()
            if profile:
                tenant = db.query(User).filter(User.id == profile.user_id).first()
    except ValueError:
        tenant = db.query(User).filter(User.email == tenant_slug_or_id).first()
        if not tenant:
            profile = (
                db.query(BusinessProfile)
                .filter(BusinessProfile.webhook_api_key == tenant_slug_or_id)
                .first()
            )
            if profile:
                tenant = db.query(User).filter(User.id == profile.user_id).first()

    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    supplied_key = x_webhook_key or x_marketing_api_key
    if not supplied_key and authorization and authorization.startswith("Bearer "):
        supplied_key = authorization.split(" ", 1)[1].strip()

    profile = db.query(BusinessProfile).filter(BusinessProfile.user_id == tenant.id).first()
    valid_keys = []
    if profile and profile.webhook_api_key:
        valid_keys.append(profile.webhook_api_key)
    if tenant.marketing_api_key:
        valid_keys.append(tenant.marketing_api_key)

    authenticated = False
    for vk in valid_keys:
        if (
            vk
            and supplied_key
            and hmac.compare_digest(supplied_key.encode("utf-8"), vk.encode("utf-8"))
        ):
            authenticated = True
            break

    if not authenticated and supplied_key and supplied_key == str(tenant.id):
        authenticated = True

    if not authenticated:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing Webhook API Key",
        )

    if not tenant.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Tenant account is inactive"
        )

    lead_name = payload.name or payload.full_name or "יקר/ה"
    raw_phone = payload.phone_number or payload.phone
    if not raw_phone:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Phone number is required"
        )

    normalized_phone = clean_phone_number(raw_phone)
    if not normalized_phone:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid phone number format"
        )

    campaign_name = payload.campaign_name or payload.campaign or "Landing Page"

    tenant_token = set_current_tenant_context(str(tenant.id))
    try:
        stmt = select(Lead).where(Lead.user_id == tenant.id, Lead.phone_number == normalized_phone)
        existing_lead = db.execute(stmt).scalar_one_or_none()

        if existing_lead:
            return {
                "status": "success",
                "message": "Lead already exists",
                "lead_id": str(existing_lead.id),
            }

        lead_source = LeadSource.LANDING_PAGE
        if campaign_name and any(
            term in campaign_name.lower() for term in ["social", "facebook", "instagram", "ad"]
        ):
            lead_source = LeadSource.SOCIAL_CAMPAIGN

        new_lead = Lead(
            user_id=tenant.id,
            name=lead_name,
            phone_number=normalized_phone,
            email=payload.email,
            source=lead_source,
            status=LeadStatus.NEW,
        )
        db.add(new_lead)
        db.commit()
        db.refresh(new_lead)

        try:
            biz_name = getattr(tenant, "business_name", None)
            if profile and profile.business_name:
                biz_name = profile.business_name
            biz_name = biz_name or "העסק שלנו"

            background_tasks.add_task(
                whatsapp_adapter.send_proactive_lead_welcome,
                to_phone=normalized_phone,
                lead_name=lead_name,
                business_name=biz_name,
            )
            from src.modules.active_closing.followup_tasks import (
                trigger_pre_call_micro_diagnosis_task,
            )

            background_tasks.add_task(
                trigger_pre_call_micro_diagnosis_task.delay,
                str(tenant.id),
                str(new_lead.id),
            )
        except Exception as ex:
            logger.error(f"Failed to dispatch proactive WhatsApp welcome: {ex}")

        return {
            "status": "success",
            "message": "Lead created and welcome message enqueued successfully",
            "lead_id": str(new_lead.id),
        }
    finally:
        reset_current_tenant_context(tenant_token)


@router.post("/webhooks/marketing/incoming-lead", status_code=status.HTTP_201_CREATED)
async def receive_incoming_lead(
    payload: IncomingLeadPayload,
    background_tasks: BackgroundTasks,
    x_marketing_api_key: str = Header(..., description="API Key for Marketing Integration"),
    db: Session = Depends(get_db),
):
    tenant = db.query(User).filter(User.marketing_api_key == x_marketing_api_key).first()
    if not tenant:
        profile = (
            db.query(BusinessProfile)
            .filter(BusinessProfile.webhook_api_key == x_marketing_api_key)
            .first()
        )
        if profile:
            tenant = db.query(User).filter(User.id == profile.user_id).first()
    if not tenant:
        raise HTTPException(status_code=401, detail="Invalid Marketing API Key")
    return await receive_universal_landing_page_lead(
        tenant_slug_or_id=str(tenant.id),
        payload=payload,
        request=None,
        background_tasks=background_tasks,
        x_webhook_key=x_marketing_api_key,
        db=db,
    )
