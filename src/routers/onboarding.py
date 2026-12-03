# src/routers/onboarding.py
import logging

import bleach
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.core.ai.rag.ingestor import ingest_tenant_document
from src.core.config import settings
from src.core.database.models import BusinessProfile, KnowledgeDocument, User
from src.core.database.session import get_db
from src.core.security.dependencies import get_current_user
from src.modules.integrations.adapters.tavily import extract_website_content

router = APIRouter(prefix="/api/v1/onboarding", tags=["Onboarding"])
logger = logging.getLogger("OnboardingRouter")


class BusinessProfileRequest(BaseModel):
    business_name: str = Field(..., min_length=2, max_length=120)
    business_type: str = Field(..., min_length=2, max_length=120)
    operating_hours: str | None = Field(default=None, max_length=255)
    location_service_area: str | None = Field(default=None, max_length=255)


class KnowledgeFactsRequest(BaseModel):
    services_and_prices: str = Field(..., min_length=5)
    faqs: str | None = Field(default=None)
    cancellation_rules: str | None = Field(default=None)


class WebsiteIngestionRequest(BaseModel):
    website_url: str = Field(..., min_length=8, max_length=2048)


@router.get("/status")
async def get_onboarding_status(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    response.headers["X-Data-TTL"] = "1"
    profile = db.query(BusinessProfile).filter(BusinessProfile.user_id == current_user.id).first()
    facts_count = (
        db.query(KnowledgeDocument)
        .filter(
            KnowledgeDocument.user_id == str(current_user.id),
            KnowledgeDocument.category == "business_facts",
        )
        .count()
    )

    return {
        "has_profile": bool(profile and profile.business_name and profile.business_type),
        "has_business_facts": facts_count > 0,
        "subscription_status": current_user.subscription_status.value,
        "plan_tier": current_user.plan_tier.value,
        "business_name": profile.business_name if profile else current_user.business_name,
        "business_type": profile.business_type if profile else current_user.business_type,
        "operating_hours": profile.operating_hours if profile else None,
        "location_service_area": profile.location_service_area if profile else None,
    }


@router.post("/profile", status_code=status.HTTP_200_OK)
async def save_onboarding_profile(
    payload: BusinessProfileRequest,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    response.headers["X-Data-TTL"] = "1"
    profile = db.query(BusinessProfile).filter(BusinessProfile.user_id == current_user.id).first()
    if not profile:
        profile = BusinessProfile(user_id=current_user.id)
        db.add(profile)

    profile.business_name = payload.business_name
    profile.business_type = payload.business_type
    profile.operating_hours = payload.operating_hours
    profile.location_service_area = payload.location_service_area

    current_user.business_name = payload.business_name
    current_user.business_type = payload.business_type

    db.commit()
    logger.info(f"Onboarding profile saved for tenant {current_user.email}")
    return {"status": "success", "message": "Business profile updated successfully"}


@router.post("/knowledge", status_code=status.HTTP_201_CREATED)
async def save_onboarding_knowledge(
    payload: KnowledgeFactsRequest,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    response.headers["X-Data-TTL"] = "1"

    content_lines = [
        "=== BUSINESS SERVICES & PRICES ===",
        payload.services_and_prices,
    ]
    if payload.faqs:
        content_lines.extend(["\n=== FREQUENTLY ASKED QUESTIONS (FAQs) ===", payload.faqs])
    if payload.cancellation_rules:
        content_lines.extend(["\n=== CANCELLATION & BOOKING RULES ===", payload.cancellation_rules])

    full_text = "\n".join(content_lines)
    raw_bytes = full_text.encode("utf-8")
    filename = f"business_facts_{current_user.id}.txt"

    try:
        doc = await ingest_tenant_document(
            db=db,
            tenant_id=str(current_user.id),
            filename=filename,
            content_type="text/plain",
            raw_bytes=raw_bytes,
            category="business_facts",
        )
        return {
            "status": "success",
            "message": "Business knowledge ingested and indexed successfully",
            "document_id": str(doc.id),
            "chunk_count": doc.chunk_count,
        }
    except Exception as e:
        logger.error(f"Onboarding knowledge ingestion failed for {current_user.email}: {e}")
        raise HTTPException(status_code=500, detail="Failed to ingest business knowledge facts")


@router.post("/website", status_code=status.HTTP_201_CREATED)
async def ingest_onboarding_website(
    payload: WebsiteIngestionRequest,
    response: Response,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    response.headers["X-Data-TTL"] = "1"
    if settings.TAVILY_API_KEY is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Website extraction is unavailable because Tavily is not configured.",
        )

    extracted_content = await extract_website_content(payload.website_url)
    sanitized_content = bleach.clean(
        extracted_content,
        tags=[],
        attributes={},
        strip=True,
    )[:20_000].strip()
    if not sanitized_content:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No extractable website content was returned for the supplied URL.",
        )

    doc = await ingest_tenant_document(
        db=db,
        tenant_id=str(current_user.id),
        filename=f"business_website_{current_user.id}.txt",
        content_type="text/plain",
        raw_bytes=sanitized_content.encode("utf-8"),
        category="business_facts",
    )
    return {
        "status": "success",
        "message": "Website business information ingested and indexed successfully",
        "document_id": str(doc.id),
        "chunk_count": doc.chunk_count,
    }
