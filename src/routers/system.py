# src/routers/system.py
import logging
import os
from datetime import UTC

import redis
from fastapi import APIRouter, Depends, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.database.session import get_db

router = APIRouter(prefix="/api/v1/system", tags=["System & Health"])
logger = logging.getLogger("SystemHealth")


@router.get("/health")
async def health_check(db: Session = Depends(get_db)):
    """
    Comprehensive system health check.
    Verifies Database (PostgreSQL/SQLite), Redis broker, and storage mount.
    """
    health_status = {
        "status": "healthy",
        "database": "unhealthy",
        "redis": "unhealthy",
        "storage": "unhealthy",
    }

    # 1. Check Database connection
    try:
        db.execute(text("SELECT 1"))
        health_status["database"] = "healthy"
    except Exception as e:
        logger.error(f"Health check failed [Database]: {e}")
        health_status["status"] = "degraded"

    # 2. Check Redis connection
    try:
        r = redis.from_url(settings.REDIS_URL)
        r.ping()
        health_status["redis"] = "healthy"
    except Exception as e:
        logger.error(f"Health check failed [Redis]: {e}")
        health_status["status"] = "degraded"

    # 3. Check Local Storage path writability
    try:
        storage_path = getattr(settings, "STORAGE_BASE_PATH", "/app/storage")
        if os.access(storage_path, os.W_OK):
            health_status["storage"] = "healthy"
        else:
            health_status["status"] = "degraded"
    except Exception as e:
        logger.error(f"Health check failed [Storage]: {e}")
        health_status["status"] = "degraded"

    if health_status["status"] != "healthy":
        return status.HTTP_503_SERVICE_UNAVAILABLE, health_status

    return health_status


@router.get("/telemetry")
async def get_admin_telemetry_overview(
    db: Session = Depends(get_db),
    current_user=Depends(
        __import__("src.core.security.dependencies", fromlist=["get_current_user"]).get_current_user
    ),
):
    """
    Admin-only FinOps, WhatsApp Conversion Funnel, and Security Audit overview across all tenants.
    """
    from datetime import datetime

    from fastapi import HTTPException
    from sqlalchemy import distinct, func

    from src.core.database.models import (
        AuditLog,
        Lead,
        LeadStatus,
        LLMUsageLog,
        Message,
        User,
        UserRole,
    )

    if current_user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required to access system telemetry.",
        )

    now_utc = datetime.now(UTC)
    day_start = now_utc.replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = now_utc.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    default_quota = getattr(settings, "DEFAULT_MONTHLY_TOKEN_QUOTA", 500_000)

    tenants = db.query(User).order_by(User.created_at.desc()).all()
    user_email_map = {str(u.id): u.email for u in tenants}

    # Aggregate daily and monthly Gemini token consumption per tenant
    daily_usage_rows = (
        db.query(
            LLMUsageLog.user_id,
            func.coalesce(func.sum(LLMUsageLog.total_tokens), 0),
        )
        .filter(LLMUsageLog.created_at >= day_start)
        .group_by(LLMUsageLog.user_id)
        .all()
    )
    daily_tokens_by_tenant = {str(uid): int(tok or 0) for uid, tok in daily_usage_rows}

    monthly_usage_rows = (
        db.query(
            LLMUsageLog.user_id,
            func.coalesce(func.sum(LLMUsageLog.total_tokens), 0),
            func.coalesce(func.sum(LLMUsageLog.estimated_cost_usd), 0.0),
            func.count(LLMUsageLog.id),
        )
        .filter(LLMUsageLog.created_at >= month_start)
        .group_by(LLMUsageLog.user_id)
        .all()
    )
    monthly_stats_by_tenant = {
        str(uid): {
            "tokens_month": int(tok or 0),
            "cost_usd": round(float(cost or 0.0), 6),
            "requests": int(cnt or 0),
        }
        for uid, tok, cost, cnt in monthly_usage_rows
    }

    # Aggregate WhatsApp lead funnel counts per tenant
    lead_status_rows = (
        db.query(Lead.user_id, Lead.status, func.count(Lead.id))
        .group_by(Lead.user_id, Lead.status)
        .all()
    )
    status_counts: dict[str, dict[str, int]] = {}
    for uid, st, cnt in lead_status_rows:
        st_val = st.value if hasattr(st, "value") else str(st)
        status_counts.setdefault(str(uid), {})[st_val] = int(cnt or 0)

    handoff_rows = (
        db.query(Lead.user_id, func.count(Lead.id))
        .filter(Lead.requires_human.is_(True))
        .group_by(Lead.user_id)
        .all()
    )
    handoff_by_tenant = {str(uid): int(cnt or 0) for uid, cnt in handoff_rows}

    engaged_rows = (
        db.query(Lead.user_id, func.count(distinct(Message.lead_id)))
        .join(Message, Message.lead_id == Lead.id)
        .filter(Message.sender_type.in_(["bot", "ai", "assistant", "agent", "business"]))
        .group_by(Lead.user_id)
        .all()
    )
    engaged_by_tenant = {str(uid): int(cnt or 0) for uid, cnt in engaged_rows}

    tenant_reports = []
    totals = {
        "tenants_count": len(tenants),
        "tokens_today": 0,
        "tokens_month": 0,
        "estimated_cost_usd_month": 0.0,
        "total_leads": 0,
        "whatsapp_engaged": 0,
        "contacted_phone": 0,
        "closed_won": 0,
    }

    for user in tenants:
        tid = str(user.id)
        t_today = daily_tokens_by_tenant.get(tid, 0)
        m_info = monthly_stats_by_tenant.get(
            tid, {"tokens_month": 0, "cost_usd": 0.0, "requests": 0}
        )
        t_month = m_info["tokens_month"]
        quota_pct = round((t_month / default_quota) * 100, 1) if default_quota > 0 else 0.0

        sc = status_counts.get(tid, {})
        total_leads = sum(sc.values())
        engaged_count = max(
            engaged_by_tenant.get(tid, 0),
            total_leads - sc.get(LeadStatus.NEW.value, 0),
        )
        phone_count = sc.get(LeadStatus.CONTACTED_PHONE.value, 0)
        won_count = sc.get(LeadStatus.CLOSED_WON.value, 0)

        totals["tokens_today"] += t_today
        totals["tokens_month"] += t_month
        totals["estimated_cost_usd_month"] = round(
            totals["estimated_cost_usd_month"] + m_info["cost_usd"], 6
        )
        totals["total_leads"] += total_leads
        totals["whatsapp_engaged"] += engaged_count
        totals["contacted_phone"] += phone_count
        totals["closed_won"] += won_count

        plan_val = user.plan_tier.value if hasattr(user.plan_tier, "value") else str(user.plan_tier)
        tenant_reports.append(
            {
                "tenant_id": tid,
                "email": user.email,
                "business_name": getattr(user, "business_name", None) or user.email,
                "plan_tier": plan_val,
                "finops": {
                    "tokens_today": t_today,
                    "tokens_month": t_month,
                    "monthly_quota": default_quota,
                    "quota_pct": quota_pct,
                    "quota_exceeded": t_month >= default_quota,
                    "estimated_cost_usd_month": m_info["cost_usd"],
                    "llm_requests_month": m_info["requests"],
                },
                "funnel": {
                    "total_leads": total_leads,
                    "whatsapp_engaged": engaged_count,
                    "qualified": sc.get(LeadStatus.QUALIFIED.value, 0),
                    "lost": sc.get(LeadStatus.LOST.value, 0),
                    "handoff_requested": handoff_by_tenant.get(tid, 0),
                    "contacted_phone": phone_count,
                    "closed_won": won_count,
                },
            }
        )

    recent_logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(25).all()
    audit_feed = [
        {
            "id": str(log.id),
            "actor_id": log.user_id,
            "actor_email": user_email_map.get(str(log.user_id)),
            "action": log.action,
            "details": log.details,
            "created_at": log.created_at.isoformat() if log.created_at else None,
        }
        for log in recent_logs
    ]

    return {
        "generated_at": now_utc.isoformat(),
        "summary": totals,
        "tenants": tenant_reports,
        "recent_audit_events": audit_feed,
    }
