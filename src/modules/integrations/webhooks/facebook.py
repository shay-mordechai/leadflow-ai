# src/routers/facebook.py
import hashlib
import hmac
import logging
from typing import Any

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.database.models import (
    AIAgent,
    Appointment,
    BusinessProfile,
    Lead,
    LeadSource,
    LeadStatus,
    Message,
    PlanTier,
    User,
)
from src.core.database.session import (
    AsyncSessionLocal,
    get_db,
    reset_current_tenant_context,
    set_current_tenant_context,
)
from src.core.security.dependencies import get_current_user
from src.core.security.validation import normalize_e164
from src.modules.integrations.adapters.whatsapp import whatsapp_adapter

router = APIRouter(prefix="/facebook", tags=["Facebook Native Integration"])
logger = logging.getLogger("FacebookIntegration")

FB_CLIENT_ID = getattr(settings, "FACEBOOK_CLIENT_ID", "YOUR_APP_ID")
FB_CLIENT_SECRET = getattr(settings, "FACEBOOK_CLIENT_SECRET", "YOUR_APP_SECRET")
FB_VERIFY_TOKEN = getattr(settings, "FACEBOOK_WEBHOOK_VERIFY_TOKEN", "my_leads_secure_token_123")
FB_API_VERSION = "v21.0"
GRAPH_API_BASE = f"https://graph.facebook.com/{FB_API_VERSION}"


def _lookup_meta_profile(db: Session, account_id: str, platform: str) -> BusinessProfile | None:
    account_column = (
        BusinessProfile.instagram_account_id
        if platform == "instagram"
        else BusinessProfile.meta_page_id
    )
    try:
        if db.get_bind().dialect.name == "postgresql":
            db.execute(text("SELECT set_config('app.rls_bypass', 'on', true)"))
        profile = db.query(BusinessProfile).filter(account_column == account_id).first()
        if profile is not None:
            db.expunge(profile)
        db.commit()
        return profile
    except Exception:
        db.rollback()
        raise


def _meta_dm_messages(payload: dict[str, Any]):
    object_type = payload.get("object")
    if object_type not in {"page", "instagram"}:
        return

    for entry in payload.get("entry", []):
        if not isinstance(entry, dict):
            continue
        account_id = str(entry.get("id", ""))
        for event in entry.get("messaging", []):
            if not isinstance(event, dict):
                continue
            message = event.get("message")
            sender_id = (event.get("sender") or {}).get("id")
            if isinstance(message, dict) and message.get("is_echo") is not True:
                yield object_type, account_id, sender_id, message, event.get("referral")

        for change in entry.get("changes", []):
            if not isinstance(change, dict) or change.get("field") != "messages":
                continue
            value = change.get("value") or {}
            message = value.get("message") or value
            sender_id = (value.get("sender") or {}).get("id")
            if isinstance(message, dict) and message.get("is_echo") is not True:
                yield object_type, account_id, sender_id, message, value.get("referral")


def _persist_meta_dm(
    db: Session,
    user: User,
    platform: str,
    sender_id: str,
    message: dict[str, Any],
    referral: dict[str, Any] | None,
) -> tuple[Lead | None, bool]:
    external_id = message.get("mid") or message.get("id")
    text_body = (message.get("text") or "").strip()
    if (
        not isinstance(external_id, str)
        or not external_id.strip()
        or not isinstance(sender_id, str)
        or not sender_id.isdecimal()
        or not text_body
    ):
        return None, False

    source = LeadSource.INSTAGRAM if platform == "instagram" else LeadSource.FACEBOOK
    existing_lead = (
        db.query(Lead)
        .filter(
            Lead.user_id == user.id,
            Lead.meta_sender_id == sender_id,
            Lead.source == source,
        )
        .first()
    )
    existing_message = db.query(Message).filter(Message.external_id == external_id).first()
    if existing_message:
        return existing_lead, True

    lead = existing_lead or Lead(
        user_id=user.id,
        name="Meta contact",
        source=source,
        status=LeadStatus.IN_PROGRESS,
        meta_sender_id=sender_id,
    )
    if existing_lead is None:
        db.add(lead)
        db.flush()

    referral_data = referral if isinstance(referral, dict) else {}
    click_id = referral_data.get("ctwa_clid")
    if isinstance(click_id, str) and click_id.strip():
        lead.ctwa_clid = click_id.strip()[:512]

    db.add(
        Message(
            lead_id=lead.id,
            sender_type="user",
            content=text_body[:8000],
            external_id=external_id.strip(),
        )
    )
    db.commit()
    return lead, False


async def _run_meta_dm_turn(
    user: User,
    profile: BusinessProfile,
    lead_id: Any,
    platform: str,
    sender_id: str,
    latest_message: str,
) -> None:
    tenant_token = set_current_tenant_context(str(user.id))
    try:
        async with AsyncSessionLocal() as db:
            lead = await db.get(Lead, lead_id)
            if lead is None:
                logger.error("Meta DM lead disappeared before AI processing")
                return
            if not lead.bot_active:
                logger.info("Meta DM received while human takeover is active")
                return

            agent = await db.scalar(select(AIAgent).where(AIAgent.user_id == user.id).limit(1))
            if agent is None or not agent.is_active:
                logger.info("Meta DM received while tenant AI agent is disabled")
                return

            from src.modules.fast_response.whatsapp_pipeline import (
                MAX_AUTOMATED_TURNS,
                PRO_MESSAGE_LIMIT,
                STARTER_MESSAGE_LIMIT,
                _dispatch_meta_conversion,
                _release_ai_message_credit,
                _reserve_ai_message_credit,
            )

            inbound_turn_count = await db.scalar(
                select(func.count(Message.id)).where(
                    Message.lead_id == lead.id,
                    Message.sender_type == "user",
                )
            )
            if (inbound_turn_count or 0) >= MAX_AUTOMATED_TURNS:
                lead.bot_active = False
                lead.requires_human = True
                await db.commit()
                logger.warning("Meta DM automated-turn cap reached; human handoff enabled")
                return

            max_message_limit = (
                PRO_MESSAGE_LIMIT if user.plan_tier == PlanTier.PRO else STARTER_MESSAGE_LIMIT
            )
            if await _reserve_ai_message_credit(db, user.id, max_message_limit) is None:
                await db.commit()
                logger.warning("Meta DM AI quota exhausted for tenant")
                return
            await db.commit()

            from src.core.ai.harness import agent_harness
            from src.modules.fast_response.conversation_memory import ConversationMemoryService

            memory = await ConversationMemoryService.get_lead_memory(db, str(user.id), str(lead.id))
            existing_appointment_ids = set(
                (
                    await db.scalars(
                        select(Appointment.id).where(
                            Appointment.user_id == user.id,
                            Appointment.lead_id == lead.id,
                            Appointment.status == "CONFIRMED",
                        )
                    )
                ).all()
            )
            await db.commit()
            try:
                result = await agent_harness.execute_turn(
                    tenant_id=str(user.id),
                    business_type=profile.business_type or user.business_type or "General",
                    business_name=profile.business_name or user.business_name or "העסק שלנו",
                    products_services=profile.products_services,
                    custom_instructions=profile.custom_instructions or agent.system_prompt,
                    lead_name=lead.name,
                    lead_source="Instagram" if platform == "instagram" else "Facebook",
                    conversation_history=memory["recent_history"],
                    latest_message=latest_message,
                    db=db,
                    lead_id=lead.id,
                )
            except Exception as inference_error:
                await _release_ai_message_credit(db, user.id)
                logger.error(
                    "Meta DM AgentHarness failed (%s)",
                    type(inference_error).__name__,
                )
                return

            await db.refresh(lead)
            lead.qualification_score = result.get("lead_qualification_score", 50)
            if result.get("needs_human_escalation", False):
                lead.bot_active = False
                lead.requires_human = True
            await db.commit()

            if lead.status == LeadStatus.QUALIFIED:
                try:
                    await _dispatch_meta_conversion(
                        db,
                        user.id,
                        lead.id,
                        "Lead",
                        f"qualified_{lead.id}",
                    )
                except Exception as conversion_error:
                    logger.error(
                        "Meta CAPI qualified Lead dispatch failed (%s)",
                        type(conversion_error).__name__,
                    )

            appointment_ids = set(
                (
                    await db.scalars(
                        select(Appointment.id).where(
                            Appointment.user_id == user.id,
                            Appointment.lead_id == lead.id,
                            Appointment.status == "CONFIRMED",
                        )
                    )
                ).all()
            )
            for appointment_id in appointment_ids - existing_appointment_ids:
                try:
                    await _dispatch_meta_conversion(
                        db,
                        user.id,
                        lead.id,
                        "Schedule",
                        f"appointment_{appointment_id}",
                    )
                except Exception as conversion_error:
                    logger.error(
                        "Meta CAPI Schedule dispatch failed (%s)",
                        type(conversion_error).__name__,
                    )

            reply_text = str(result.get("reply_text") or "").strip()
            if not reply_text:
                logger.warning("AgentHarness returned an empty Meta DM reply")
                return

            receiver_id = (
                profile.instagram_account_id if platform == "instagram" else profile.meta_page_id
            )
            access_token = (profile.meta_access_token or settings.META_ACCESS_TOKEN or "").strip()
            if not receiver_id or not receiver_id.isdecimal() or not access_token:
                logger.error(
                    "Meta DM reply skipped because tenant Graph credentials are incomplete"
                )
                return

            async with httpx.AsyncClient(timeout=10.0, follow_redirects=False) as client:
                response = await client.post(
                    f"{GRAPH_API_BASE}/{receiver_id}/messages",
                    headers={"Authorization": f"Bearer {access_token}"},
                    json={"recipient": {"id": sender_id}, "message": {"text": reply_text}},
                )
                response.raise_for_status()
                response_data = response.json()

            outbound_id = (
                response_data.get("message_id") if isinstance(response_data, dict) else None
            )
            db.add(
                Message(
                    lead_id=lead.id,
                    sender_type="bot",
                    content=reply_text,
                    external_id=outbound_id,
                )
            )
            await db.commit()
    finally:
        reset_current_tenant_context(tenant_token)


@router.get("/auth/url")
async def get_facebook_oauth_url(current_user: User = Depends(get_current_user)):
    redirect_uri = f"{settings.API_BASE_URL}/api/v1/facebook/auth/callback"
    scope = (
        "pages_show_list,pages_read_engagement,pages_manage_ads,leads_retrieval,"
        "pages_messaging,instagram_basic,instagram_manage_messages"
    )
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
        logger.info("Facebook OAuth callback completed for a mapped user")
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

    if not secret:
        logger.error("Meta webhook secret is not configured; rejecting POST.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Meta webhook signature secret is not configured",
        )
    if not x_hub_signature_256 or not x_hub_signature_256.startswith("sha256="):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Signature missing")

    expected_hash = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    received_hash = x_hub_signature_256.split("=", 1)[1].strip().lower()
    if len(received_hash) != 64 or not hmac.compare_digest(
        received_hash.encode("utf-8"), expected_hash.encode("ascii")
    ):
        logger.error("SECURITY ALERT: Invalid Meta webhook signature")
        raise HTTPException(status_code=403, detail="Invalid signature")

    try:
        payload = await request.json()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON payload") from exc
    if not isinstance(payload, dict) or payload.get("object") not in {"page", "instagram"}:
        raise HTTPException(status_code=400, detail="Unsupported Meta webhook object")

    try:
        for entry in payload.get("entry", []):
            page_id = str(entry.get("id", ""))
            for change in entry.get("changes", []):
                if change.get("field") == "leadgen":
                    leadgen_data = change.get("value", {})
                    lead_id = leadgen_data.get("leadgen_id") or leadgen_data.get("id")

                    if not lead_id:
                        continue

                    profile = _lookup_meta_profile(db, page_id, "page")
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

                    normalized_phone = normalize_e164(lead_phone)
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

        for platform, account_id, sender_id, message, referral in _meta_dm_messages(payload):
            profile = _lookup_meta_profile(db, account_id, platform)
            user = db.query(User).filter(User.id == profile.user_id).first() if profile else None
            if profile is None or user is None:
                logger.warning("Meta DM received for an unmapped business account")
                continue

            tenant_token = set_current_tenant_context(str(user.id))
            try:
                lead, duplicate = _persist_meta_dm(
                    db,
                    user,
                    platform,
                    sender_id,
                    message,
                    referral if isinstance(referral, dict) else message.get("referral"),
                )
            finally:
                reset_current_tenant_context(tenant_token)

            if lead is None:
                logger.info("Skipping incomplete Meta DM event")
                continue

            if not duplicate:
                await _run_meta_dm_turn(
                    user,
                    profile,
                    lead.id,
                    platform,
                    sender_id,
                    message["text"].strip()[:8000],
                )

        return Response(content="EVENT_RECEIVED", status_code=status.HTTP_200_OK)

    except Exception as error:
        logger.exception("Meta webhook processing failed (%s)", type(error).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Meta webhook processing failed",
        ) from error
