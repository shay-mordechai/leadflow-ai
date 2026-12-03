import ipaddress
import logging
import os
import urllib.parse

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.database.models import AIAgent, Integration, PhoneNumber, User
from src.core.database.session import get_db
from src.core.security.dependencies import get_current_user
from src.core.security.encryption import protector
from src.core.security.rate_limiter import limiter
from src.core.security.validation import normalize_e164

router = APIRouter(tags=["Meta Embedded Signup"])
logger = logging.getLogger("MetaEmbeddedSignup")

GRAPH_API_VERSION = getattr(settings, "GRAPH_API_VERSION", "v21.0") or "v21.0"
GRAPH_HOST = "graph.facebook.com"
GRAPH_ORIGIN = f"https://{GRAPH_HOST}"


class EmbeddedSignupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=4096)
    waba_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")
    phone_number_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")


def _validate_graph_url(url: str) -> None:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname != GRAPH_HOST:
        raise HTTPException(status_code=400, detail="Invalid Graph API destination")
    if parsed.port is not None:
        raise HTTPException(status_code=400, detail="Invalid Graph API destination")
    try:
        ipaddress.ip_address(parsed.hostname)
    except ValueError:
        return
    raise HTTPException(status_code=400, detail="Graph API destination must be a hostname")


async def exchange_authorization_code(code: str) -> str:
    """Exchange a short-lived Facebook Login code for a user access token."""
    url = f"{GRAPH_ORIGIN}/{GRAPH_API_VERSION}/oauth/access_token"
    _validate_graph_url(url)

    client_id = (
        os.getenv("FACEBOOK_CLIENT_ID") or getattr(settings, "FACEBOOK_CLIENT_ID", "") or ""
    ).strip()
    client_secret = (
        os.getenv("FACEBOOK_CLIENT_SECRET") or getattr(settings, "FACEBOOK_CLIENT_SECRET", "") or ""
    ).strip()
    if not client_id or not client_secret:
        raise HTTPException(status_code=503, detail="Meta OAuth is not configured")

    async with httpx.AsyncClient(timeout=10.0, follow_redirects=False) as client:
        response = await client.get(
            url,
            params={
                "client_id": client_id,
                "client_secret": client_secret,
                "code": code,
            },
        )
    if response.status_code >= 400:
        logger.warning(
            "Meta authorization code exchange failed with status=%s", response.status_code
        )
        raise HTTPException(status_code=400, detail="Failed to exchange Meta authorization code")

    access_token = (response.json().get("access_token") or "").strip()
    if not access_token:
        raise HTTPException(status_code=400, detail="Meta did not return an access token")
    return access_token


async def subscribe_waba_to_app(waba_id: str, access_token: str) -> None:
    """Subscribe a WhatsApp Business Account to this app webhook."""
    url = f"{GRAPH_ORIGIN}/{GRAPH_API_VERSION}/{waba_id}/subscribed_apps"
    _validate_graph_url(url)
    async with httpx.AsyncClient(timeout=10.0, follow_redirects=False) as client:
        response = await client.post(
            url,
            params={"subscribed_fields": "messages,messaging_handovers"},
            headers={"Authorization": f"Bearer {access_token}"},
        )
    if response.status_code >= 400:
        logger.warning("WABA webhook subscription failed with status=%s", response.status_code)
        raise HTTPException(status_code=502, detail="Failed to subscribe WABA webhook")


async def fetch_phone_number(phone_number_id: str, access_token: str) -> str:
    """Fetch and normalize a registered phone number from Meta."""
    url = f"{GRAPH_ORIGIN}/{GRAPH_API_VERSION}/{phone_number_id}"
    _validate_graph_url(url)
    async with httpx.AsyncClient(timeout=10.0, follow_redirects=False) as client:
        response = await client.get(
            url,
            params={"fields": "display_phone_number"},
            headers={"Authorization": f"Bearer {access_token}"},
        )
    if response.status_code >= 400:
        logger.warning("Phone number lookup failed with status=%s", response.status_code)
        raise HTTPException(status_code=502, detail="Failed to register Meta phone number")

    display_number = (response.json().get("display_phone_number") or "").strip()
    normalized = normalize_e164(display_number)
    if not normalized:
        raise HTTPException(status_code=400, detail="Meta returned an invalid phone number")
    return normalized


@router.post("/embedded-signup")
@limiter.limit("10/minute")
async def embedded_signup(
    payload: EmbeddedSignupRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    access_token = await exchange_authorization_code(payload.code)
    await subscribe_waba_to_app(payload.waba_id, access_token)
    normalized_number = await fetch_phone_number(payload.phone_number_id, access_token)

    encrypted_token = protector.encrypt(access_token)
    if not encrypted_token:
        raise HTTPException(status_code=500, detail="Failed to protect Meta access token")

    phone_record = (
        db.query(PhoneNumber)
        .filter(PhoneNumber.owner_id == current_user.id)
        .filter(PhoneNumber.provider == "meta")
        .first()
    )
    if phone_record is None:
        phone_record = db.query(PhoneNumber).filter(PhoneNumber.number == normalized_number).first()
    if phone_record is not None and phone_record.owner_id != current_user.id:
        raise HTTPException(status_code=409, detail="Phone number is assigned to another tenant")

    if phone_record is None:
        phone_record = PhoneNumber(
            number=normalized_number,
            provider="meta",
            provider_id=payload.phone_number_id,
            owner_id=current_user.id,
            country_code="IL",
            is_active=True,
        )
        db.add(phone_record)
        db.flush()
    else:
        phone_record.number = normalized_number
        phone_record.provider = "meta"
        phone_record.provider_id = payload.phone_number_id
        phone_record.is_active = True

    integration = (
        db.query(Integration)
        .filter(Integration.user_id == current_user.id)
        .filter(Integration.platform_name == "meta_whatsapp")
        .first()
    )
    if integration is None:
        integration = Integration(
            user_id=current_user.id,
            platform_name="meta_whatsapp",
            access_token=encrypted_token,
        )
        db.add(integration)
    else:
        integration.access_token = encrypted_token

    agent = db.query(AIAgent).filter(AIAgent.user_id == current_user.id).first()
    if agent is not None:
        agent.phone_number_id = phone_record.id

    db.commit()
    db.refresh(phone_record)
    logger.info(
        "Meta Embedded Signup completed for tenant=%s phone=%s",
        current_user.id,
        normalized_number[-4:],
    )
    return {
        "status": "connected",
        "waba_id": payload.waba_id,
        "phone_number_id": payload.phone_number_id,
        "phone_number": normalized_number,
    }
