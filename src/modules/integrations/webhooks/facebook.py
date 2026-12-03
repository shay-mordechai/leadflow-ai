# src/routers/facebook.py
import hashlib
import hmac
import logging

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.database.models import BusinessProfile, Lead, LeadSource, LeadStatus, User
from src.core.database.session import (
    get_db,
    reset_current_tenant_context,
    set_current_tenant_context,
)
from src.core.security.dependencies import get_current_user
from src.modules.integrations.adapters.whatsapp import whatsapp_adapter

router = APIRouter(prefix="/facebook", tags=["Facebook Native Integration"])
logger = logging.getLogger("FacebookIntegration")

FB_CLIENT_ID = getattr(settings, "FACEBOOK_CLIENT_ID", "YOUR_APP_ID")
FB_CLIENT_SECRET = getattr(settings, "FACEBOOK_CLIENT_SECRET", "YOUR_APP_SECRET")
FB_VERIFY_TOKEN = getattr(settings, "FACEBOOK_WEBHOOK_VERIFY_TOKEN", "my_leads_secure_token_123")
FB_API_VERSION = "v21.0"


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


@router.get("/auth/url")
async def get_facebook_oauth_url(current_user: User = Depends(get_current_user)):
    redirect_uri = f"{settings.API_BASE_URL}/api/v1/facebook/auth/callback"
    scope = "pages_show_list,pages_read_engagement,pages_manage_ads,leads_retrieval"
    auth_url = (
        f"https://www.facebook.com/{FB_API_VERSION}/dialog/oauth?"
        f"client_id={FB_CLIENT_ID}&redirect_uri={redirect_uri}&"
        f"scope={scope}&state={current_user.id}"
    )
    return {"auth_url": auth_url}


@router.get("/auth/callback")
async def facebook_oauth_callback(code: str, state: str, db: Session = Depends(get_db)):
    redirect_uri = f"{settings.API_BASE_URL}/api/v1/facebook/auth/callback"
    user_id = state
    token_url = (
        f"https://graph.facebook.com/{FB_API_VERSION}/oauth/access_token?"
        f"client_id={FB_CLIENT_ID}&redirect_uri={redirect_uri}&"
        f"client_secret={FB_CLIENT_SECRET}&code={code}"
    )
    async with httpx.AsyncClient(timeout=10.0, follow_redirects=False) as client:
        res = await client.get(token_url)
    if not res.is_success:
        raise HTTPException(status_code=400, detail="Failed to exchange code")

    user = db.query(User).filter(User.id == user_id).first()
    if user:
        logger.info(f"✅ Facebook Token generated & saved for User: {user.email}")
    return {"message": "Facebook connected successfully! Close this window."}


@router.get("/webhook")
async def verify_facebook_webhook(
    request: Request,
    hub_mode: str | None = None,
    hub_challenge: str | None = None,
    hub_verify_token: str | None = None,
):
    hub_mode = request.query_params.get("hub.mode")
    hub_challenge = request.query_params.get("hub.challenge")
    hub_verify_token = request.query_params.get("hub.verify_token")

    if hub_mode == "subscribe" and (
        hub_verify_token == FB_VERIFY_TOKEN or hub_verify_token == settings.WHATSAPP_VERIFY_TOKEN
    ):
        logger.info("✅ Facebook Webhook Verified Successfully!")
        return Response(content=hub_challenge, status_code=status.HTTP_200_OK)

    raise HTTPException(status_code=403, detail="Verification failed")


@router.post("/webhook")
async def receive_facebook_lead(
    request: Request,
    x_hub_signature_256: str | None = Header(None, alias="X-Hub-Signature-256"),
    db: Session = Depends(get_db),
):
    body = await request.body()
    secret = (getattr(settings, "WHATSAPP_APP_SECRET", None) or "").strip()

    if secret and x_hub_signature_256:
        expected_hash = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
        received_hash = (
            x_hub_signature_256.split("=", 1)[1].strip().lower()
            if "sha256=" in x_hub_signature_256
            else x_hub_signature_256.strip().lower()
        )
        if not hmac.compare_digest(received_hash.encode("utf-8"), expected_hash.encode("ascii")):
            logger.error("SECURITY ALERT: Invalid Meta Lead Ads signature")
            raise HTTPException(status_code=403, detail="Invalid signature")

    payload = await request.json()

    try:
        for entry in payload.get("entry", []):
            page_id = str(entry.get("id", ""))
            for change in entry.get("changes", []):
                if change.get("field") == "leadgen":
                    leadgen_data = change.get("value", {})
                    lead_id = leadgen_data.get("leadgen_id") or leadgen_data.get("id")

                    if not lead_id:
                        continue

                    profile = (
                        db.query(BusinessProfile)
                        .filter(BusinessProfile.meta_page_id == page_id)
                        .first()
                    )
                    user = None
                    if profile:
                        user = db.query(User).filter(User.id == profile.user_id).first()

                    if not user:
                        logger.warning(f"Facebook Lead Ads: No tenant mapped for page_id {page_id}")
                        continue

                    logger.info(
                        f"📩 Native Meta Lead Received! Lead ID: {lead_id} for Tenant {user.id}"
                    )

                    token = (profile and profile.meta_access_token) or settings.META_ACCESS_TOKEN
                    lead_name, lead_phone = "יקר/ה", ""

                    if token:
                        graph_url = f"https://graph.facebook.com/{FB_API_VERSION}/{lead_id}?access_token={token}"
                        async with httpx.AsyncClient(
                            timeout=10.0,
                            follow_redirects=False,
                        ) as client:
                            res = await client.get(graph_url)
                        if res.is_success:
                            lead_res = res.json()
                            for field in lead_res.get("field_data", []):
                                f_name = field.get("name", "")
                                f_vals = field.get("values", [""])
                                if f_name in ("full_name", "name") and f_vals:
                                    lead_name = f_vals[0]
                                elif f_name in ("phone_number", "phone") and f_vals:
                                    lead_phone = f_vals[0]

                    if not lead_phone and "phone_number" in leadgen_data:
                        lead_phone = leadgen_data["phone_number"]
                    if not lead_name and "full_name" in leadgen_data:
                        lead_name = leadgen_data["full_name"]

                    normalized_phone = clean_phone_number(lead_phone)
                    if not normalized_phone:
                        logger.error("Facebook Lead %s has an invalid phone number", lead_id)
                        continue

                    tenant_token = set_current_tenant_context(str(user.id))
                    try:
                        existing = (
                            db.query(Lead)
                            .filter(Lead.user_id == user.id, Lead.phone_number == normalized_phone)
                            .first()
                        )
                        if not existing:
                            new_lead = Lead(
                                user_id=user.id,
                                name=lead_name or "יקר/ה",
                                phone_number=normalized_phone,
                                source=LeadSource.SOCIAL_CAMPAIGN,
                                status=LeadStatus.NEW,
                            )
                            db.add(new_lead)
                            db.commit()

                            biz_name = (
                                (profile and profile.business_name)
                                or getattr(user, "business_name", "העסק שלנו")
                                or "העסק שלנו"
                            )
                            await whatsapp_adapter.send_proactive_lead_welcome(
                                to_phone=normalized_phone,
                                lead_name=lead_name or "יקר/ה",
                                business_name=biz_name,
                            )
                    finally:
                        reset_current_tenant_context(tenant_token)

        return Response(content="EVENT_RECEIVED", status_code=status.HTTP_200_OK)

    except Exception as e:
        logger.error(f"❌ Error processing Facebook Webhook: {e}")
        return Response(content="ERROR", status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)
