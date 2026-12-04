"""
Tests for AI FinOps token tracking, threshold alerts, WhatsApp conversion funnel
status transitions, and Admin telemetry overview endpoint.
"""

import os
from unittest.mock import AsyncMock, MagicMock, patch

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.core.ai.llm_router import GeminiTieredRouter, TenantBudgetExceededError
from src.core.database.models import (
    Base,
    Lead,
    LeadStatus,
    LLMUsageLog,
    PlanTier,
    User,
    UserRole,
)
from src.core.database.session import get_db
from src.core.monitoring.telemetry import record_llm_usage
from src.core.security.dependencies import get_current_user
from src.main import app


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.mark.asyncio
async def test_record_llm_usage_and_80_percent_warning_dedup(db_session):
    """Verify LLMUsageLog persistence and single-fire 80% monthly quota warning alert."""
    tenant = User(
        name="FinOps Tenant",
        email="finops@my-leads.app",
        hashed_password="hashed_secret_password",
        role=UserRole.CLIENT,
        plan_tier=PlanTier.PRO,
    )
    db_session.add(tenant)
    db_session.commit()

    fake_redis = MagicMock()
    # First call sets the monthly dedup key (True), second call sees it already set (False)
    fake_redis.set = AsyncMock(side_effect=[True, False])

    dispatched_alerts: list[dict] = []

    with patch(
        "src.core.monitoring.telemetry._schedule_webhook_dispatch",
        side_effect=lambda payload: dispatched_alerts.append(payload),
    ):
        # 85% of 10,000 token quota -> should emit llm.quota_warning once
        await record_llm_usage(
            tenant_id=str(tenant.id),
            model="gemini-3-flash-preview",
            prompt_tokens=6000,
            completion_tokens=2500,
            total_tokens=8500,
            estimated_cost_usd=0.0012,
            latency_ms=340.5,
            max_monthly_tokens=10_000,
            redis_client=fake_redis,
            db=db_session,
        )
        db_session.commit()

        # Second call pushes total to 95% -> deduplicated by Redis
        await record_llm_usage(
            tenant_id=str(tenant.id),
            model="gemini-3-flash-preview",
            prompt_tokens=700,
            completion_tokens=300,
            total_tokens=1000,
            estimated_cost_usd=0.0002,
            latency_ms=210.0,
            max_monthly_tokens=10_000,
            redis_client=fake_redis,
            db=db_session,
        )
        db_session.commit()

    logs = db_session.query(LLMUsageLog).filter(LLMUsageLog.user_id == str(tenant.id)).all()
    assert len(logs) == 2
    assert sum(row.total_tokens for row in logs) == 9500
    assert len(dispatched_alerts) == 1
    assert dispatched_alerts[0]["action"] == "llm.quota_warning"
    assert dispatched_alerts[0]["severity"] == "WARNING"


@pytest.mark.asyncio
async def test_router_quota_exceeded_emits_high_alert():
    """Verify exceeding monthly token cap raises TenantBudgetExceededError and emits HIGH alert."""
    router = GeminiTieredRouter(gemini_client=MagicMock(), redis_client=None)
    dispatched: list[dict] = []

    with patch(
        "src.core.monitoring.telemetry._schedule_webhook_dispatch",
        side_effect=lambda payload: dispatched.append(payload),
    ):
        await router.verify_and_record_budget(
            "tenant-123", estimated_tokens=900, max_monthly_tokens=1000
        )
        with pytest.raises(TenantBudgetExceededError):
            await router.verify_and_record_budget(
                "tenant-123", estimated_tokens=200, max_monthly_tokens=1000
            )

    assert len(dispatched) == 1
    assert dispatched[0]["action"] == "llm.quota_exceeded"
    assert dispatched[0]["severity"] == "HIGH"


def test_lead_funnel_status_and_admin_telemetry_endpoint(db_session):
    """Verify PATCH /leads/{id}/status funnel updates, tenant isolation, and GET /system/telemetry."""
    admin_user = User(
        name="System Admin",
        email="admin@my-leads.app",
        hashed_password="hashed_secret_password",
        role=UserRole.ADMIN,
        plan_tier=PlanTier.PRO,
    )
    tenant_a = User(
        name="Client A",
        email="client-a@my-leads.app",
        hashed_password="hashed_secret_password",
        role=UserRole.CLIENT,
        plan_tier=PlanTier.PRO,
    )
    tenant_b = User(
        name="Client B",
        email="client-b@my-leads.app",
        hashed_password="hashed_secret_password",
        role=UserRole.CLIENT,
        plan_tier=PlanTier.STARTER,
    )
    db_session.add_all([admin_user, tenant_a, tenant_b])
    db_session.commit()

    lead_1 = Lead(
        user_id=tenant_a.id, name="Dana", phone_number="972501111111", status=LeadStatus.NEW
    )
    lead_2 = Lead(
        user_id=tenant_a.id, name="Noam", phone_number="972502222222", status=LeadStatus.QUALIFIED
    )
    lead_b = Lead(
        user_id=tenant_b.id, name="Other", phone_number="972503333333", status=LeadStatus.NEW
    )
    db_session.add_all([lead_1, lead_2, lead_b])
    db_session.add(
        LLMUsageLog(
            user_id=str(tenant_a.id),
            model="gemini-3-flash-preview",
            prompt_tokens=1200,
            completion_tokens=400,
            total_tokens=1600,
            estimated_cost_usd=0.00021,
            latency_ms=280.0,
        )
    )
    db_session.commit()

    active_user = {"current": tenant_a}

    def override_get_db():
        yield db_session

    def override_get_current_user():
        return active_user["current"]

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user

    try:
        with TestClient(app, base_url="https://localhost") as client:
            # 1. Tenant A updates lead_1 -> CONTACTED_PHONE and lead_2 -> CLOSED_WON
            res1 = client.patch(
                f"/api/v1/leads/{lead_1.id}/status",
                json={"status": "CONTACTED_PHONE"},
            )
            assert res1.status_code == 200
            assert res1.json()["status"] == "CONTACTED_PHONE"

            res2 = client.patch(
                f"/api/v1/leads/{lead_2.id}/status",
                json={"status": "CLOSED_WON"},
            )
            assert res2.status_code == 200
            assert res2.json()["status"] == "CLOSED_WON"

            # 2. Cross-tenant isolation: Tenant A cannot update Tenant B's lead
            res_cross = client.patch(
                f"/api/v1/leads/{lead_b.id}/status",
                json={"status": "CLOSED_WON"},
            )
            assert res_cross.status_code == 404

            # 3. Non-admin cannot access /api/v1/system/telemetry
            res_forbidden = client.get("/api/v1/system/telemetry")
            assert res_forbidden.status_code == 403

            # 4. Admin retrieves aggregated FinOps, WhatsApp funnel, and Audit trail
            active_user["current"] = admin_user
            res_admin = client.get("/api/v1/system/telemetry")
            assert res_admin.status_code == 200
            body = res_admin.json()

            assert body["summary"]["tokens_month"] == 1600
            assert body["summary"]["contacted_phone"] == 1
            assert body["summary"]["closed_won"] == 1
            assert any(ev["action"] == "lead.status_updated" for ev in body["recent_audit_events"])
    finally:
        app.dependency_overrides.clear()
