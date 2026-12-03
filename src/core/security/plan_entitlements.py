"""Atomic Redis counters for plan-gated premium features."""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime

import redis
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

from src.core.config import settings
from src.core.config.policy import get_plan_entitlements

logger = logging.getLogger("PlanEntitlements")

_CONSUME_LIMITED_USE = """
local current = tonumber(redis.call('GET', KEYS[1]) or '0')
local limit = tonumber(ARGV[1])
if current >= limit then
    return {0, 0}
end
local updated = redis.call('INCR', KEYS[1])
local ttl = tonumber(ARGV[2])
if updated == 1 and ttl > 0 then
    redis.call('EXPIRE', KEYS[1], ttl)
end
return {1, limit - updated}
"""

_COUNTER_TTL_SECONDS = 45 * 24 * 60 * 60
_redis_client = None


class PremiumQuotaExceeded(HTTPException):
    """Raised when a tenant has exhausted a Basic-tier premium taste."""

    def __init__(self) -> None:
        super().__init__(status_code=402, detail="Premium quota exceeded")


@dataclass(frozen=True)
class EntitlementResult:
    allowed: bool
    remaining_premium_tastes: int | None


def _get_redis_client():
    global _redis_client
    if _redis_client is None:
        _redis_client = redis.from_url(settings.REDIS_URL, decode_responses=True)
    return _redis_client


def consume_plan_entitlement(
    tenant_id: str,
    plan_tier: object,
    feature: str,
) -> EntitlementResult:
    """Atomically consume one allowed use, scoped to a tenant, feature, and quota period."""
    entitlements = get_plan_entitlements(plan_tier)
    limits = {
        "pre_call_brief": entitlements["max_pre_call_briefs_per_month"],
        "call_analysis": entitlements["max_call_analyses_per_month"],
        "lead_warming": None if entitlements["lead_warming_enabled"] else 0,
        "marketing_advisor": entitlements["max_marketing_advisor_tastes"],
    }
    if feature not in limits:
        raise ValueError(f"Unknown plan entitlement feature: {feature}")

    limit = limits[feature]
    if limit is None:
        return EntitlementResult(allowed=True, remaining_premium_tastes=None)
    if limit == 0:
        return EntitlementResult(allowed=False, remaining_premium_tastes=0)

    period = "lifetime" if feature == "marketing_advisor" else datetime.now(UTC).strftime("%Y-%m")
    key = f"plan-entitlement:{tenant_id}:{period}:{feature}"
    ttl = 0 if period == "lifetime" else _COUNTER_TTL_SECONDS
    try:
        allowed, remaining = _get_redis_client().eval(
            _CONSUME_LIMITED_USE,
            1,
            key,
            limit,
            ttl,
        )
    except redis.RedisError as exc:
        logger.error(
            "Plan entitlement counter unavailable for tenant %s and feature %s (%s)",
            tenant_id,
            feature,
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=503,
            detail="Plan entitlement service unavailable",
        ) from exc

    return EntitlementResult(
        allowed=bool(int(allowed)),
        remaining_premium_tastes=int(remaining),
    )


def require_plan_entitlement(tenant_id: str, plan_tier: object, feature: str) -> EntitlementResult:
    """Consume an entitlement or raise the API-compatible premium quota exception."""
    result = consume_plan_entitlement(tenant_id, plan_tier, feature)
    if not result.allowed:
        raise PremiumQuotaExceeded()
    return result


async def premium_quota_exceeded_response(
    _request: Request, _exc: PremiumQuotaExceeded
) -> JSONResponse:
    """Return the standard upgrade payload when a Basic-tier taste is exhausted."""
    return JSONResponse(
        status_code=402,
        content={
            "detail": "Premium quota exceeded",
            "upgrade_required": True,
            "remaining_premium_tastes": 0,
        },
    )
