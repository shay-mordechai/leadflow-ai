"""
Centralized Security Audit, AI FinOps Token Tracking, and Outbound Alerting Service.
Persists structured audit trails to PostgreSQL/SQLite and forwards high-priority
events asynchronously to an external SecOps webhook (Cloudflare Triage Worker / RunReveal).
"""

import asyncio
import logging
from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.database.models import AuditLog, LLMUsageLog
from src.core.database.session import SessionLocal

logger = logging.getLogger("TelemetryService")

WEBHOOK_ACTION_PREFIXES = (
    "llm.quota_",
    "security.",
    "dlp.",
    "auth.failed",
    "webhook.invalid",
)


async def _post_webhook_alert(payload: dict[str, Any]) -> None:
    """Send a non-blocking alert payload to the configured external SecOps webhook."""
    webhook_url = (getattr(settings, "ALERT_WEBHOOK_URL", "") or "").strip()
    if not webhook_url:
        return

    headers: dict[str, str] = {"Content-Type": "application/json"}
    webhook_secret = (getattr(settings, "ALERT_WEBHOOK_SECRET", "") or "").strip()
    if webhook_secret:
        headers["X-RunReveal-Secret"] = webhook_secret
        headers["Authorization"] = f"Bearer {webhook_secret}"

    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.post(webhook_url, json=payload, headers=headers)
            if resp.status_code >= 400:
                logger.warning(
                    "SecOps webhook returned HTTP %s for action=%s",
                    resp.status_code,
                    payload.get("action"),
                )
    except Exception as exc:
        logger.warning("Failed to dispatch SecOps webhook alert: %s", exc)


def _schedule_webhook_dispatch(payload: dict[str, Any]) -> None:
    """Schedule webhook dispatch on the active event loop without blocking request latency."""
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(_post_webhook_alert(payload))
    except RuntimeError:
        logger.debug("No running event loop; skipping async webhook dispatch.")


def emit_event(
    *,
    actor_id: str,
    action: str,
    severity: str = "INFO",
    tenant_id: str | None = None,
    ip_address: str | None = None,
    details: dict[str, Any] | None = None,
    db: Session | AsyncSession | None = None,
    forward_webhook: bool | None = None,
) -> None:
    """
    Record an auditable security or business event ("who did what") in audit_logs
    and forward high-severity or FinOps threshold events to the external SecOps pipeline.
    """
    normalized_severity = severity.upper()
    enriched_details: dict[str, Any] = {
        "severity": normalized_severity,
        "tenant_id": str(tenant_id) if tenant_id else str(actor_id),
        **(details or {}),
    }
    if ip_address:
        enriched_details["ip_address"] = ip_address

    is_async_db = isinstance(db, AsyncSession)
    owns_session = db is None or is_async_db
    session: Session = SessionLocal() if owns_session else db  # type: ignore[assignment]
    try:
        audit_row = AuditLog(
            user_id=str(actor_id),
            action=action,
            details=enriched_details,
        )
        session.add(audit_row)
        if owns_session:
            session.commit()
        else:
            session.flush()
    except Exception as exc:
        if owns_session:
            session.rollback()
        logger.warning("Failed to persist AuditLog for action=%s: %s", action, exc)
    finally:
        if owns_session:
            session.close()

    should_forward = (
        forward_webhook
        if forward_webhook is not None
        else (
            normalized_severity in {"WARNING", "HIGH", "CRITICAL"}
            or action.startswith(WEBHOOK_ACTION_PREFIXES)
        )
    )
    if should_forward:
        _schedule_webhook_dispatch(
            {
                "timestamp": datetime.now(UTC).isoformat(),
                "source": "leadflow-backend",
                "severity": normalized_severity,
                "actor_id": str(actor_id),
                "tenant_id": str(tenant_id) if tenant_id else str(actor_id),
                "action": action,
                "details": enriched_details,
            }
        )


async def record_llm_usage(
    *,
    tenant_id: str,
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    total_tokens: int,
    estimated_cost_usd: float,
    latency_ms: float,
    complexity: str | None = None,
    lead_id: str | None = None,
    cache_hit: bool = False,
    source_action: str = "whatsapp_agent",
    max_monthly_tokens: int | None = None,
    redis_client: Any = None,
    db: Session | AsyncSession | None = None,
) -> None:
    """
    Persist per-request Gemini token usage to llm_usage_logs (supporting both sync
    Session and AsyncSession) and trigger an 80% FinOps quota warning alert once per month.
    """
    quota_limit = max_monthly_tokens or getattr(settings, "DEFAULT_MONTHLY_TOKEN_QUOTA", 500_000)
    now_utc = datetime.now(UTC)
    month_start = now_utc.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    is_async_db = isinstance(db, AsyncSession)
    owns_session = db is None
    session: Any = db if db is not None else SessionLocal()
    monthly_total = total_tokens

    try:
        usage_row = LLMUsageLog(
            user_id=str(tenant_id),
            lead_id=str(lead_id) if lead_id else None,
            model=model,
            complexity=complexity,
            prompt_tokens=max(int(prompt_tokens), 0),
            completion_tokens=max(int(completion_tokens), 0),
            total_tokens=max(int(total_tokens), 0),
            estimated_cost_usd=float(estimated_cost_usd),
            latency_ms=float(latency_ms),
            cache_hit=bool(cache_hit),
            source_action=source_action,
        )
        session.add(usage_row)
        stmt = select(func.coalesce(func.sum(LLMUsageLog.total_tokens), 0)).where(
            LLMUsageLog.user_id == str(tenant_id),
            LLMUsageLog.created_at >= month_start,
        )

        if is_async_db:
            await session.flush()
            result = await session.execute(stmt)
            db_sum = result.scalar()
        else:
            if owns_session:
                session.commit()
            else:
                session.flush()
            db_sum = session.execute(stmt).scalar()

        monthly_total = int(db_sum or total_tokens)
    except Exception as exc:
        if owns_session:
            session.rollback()
        logger.warning("Failed to record LLMUsageLog for tenant=%s: %s", tenant_id, exc)
    finally:
        if owns_session:
            session.close()

    # Check 80% monthly token threshold and deduplicate warning per month
    if quota_limit > 0 and monthly_total >= int(quota_limit * 0.8):
        month_tag = now_utc.strftime("%Y-%m")
        warn_key = f"tenant:{tenant_id}:quota_warned:{month_tag}"
        should_warn = True

        if redis_client is not None:
            try:
                was_set = await redis_client.set(warn_key, "1", nx=True, ex=35 * 86400)
                should_warn = bool(was_set)
            except Exception as redis_err:
                logger.debug("Redis quota warning dedup skipped: %s", redis_err)

        if should_warn:
            pct = round((monthly_total / quota_limit) * 100, 1)
            emit_event(
                actor_id=str(tenant_id),
                tenant_id=str(tenant_id),
                action="llm.quota_warning",
                severity="WARNING",
                details={
                    "monthly_tokens": monthly_total,
                    "quota_limit": quota_limit,
                    "utilization_pct": pct,
                    "model": model,
                },
                forward_webhook=True,
            )
