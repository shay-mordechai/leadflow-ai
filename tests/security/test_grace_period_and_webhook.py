"""Security regression and unit tests for payment webhook signature validation and grace period DLP tagging."""

import hashlib
import hmac
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.requests import Request

from src.core.database.models import Base, Lead, LeadStatus, SubscriptionStatus, User
from src.modules.fast_response import leads_router
from src.modules.integrations.adapters import billing_tasks
from src.modules.integrations.webhooks import meshulam


def test_meshulam_signature_verification_valid():
    api_key = "test-meshulam-secret"
    data = {"transactionId": "12345", "sum": "100", "status": "1"}
    data_str = "123451001"
    sig = hmac.new(api_key.encode(), data_str.encode(), hashlib.sha256).hexdigest()
    data["signature"] = sig

    assert meshulam.verify_meshulam_signature(data, api_key) is True


def test_meshulam_signature_verification_invalid():
    api_key = "test-meshulam-secret"
    data = {"transactionId": "12345", "sum": "100", "status": "1", "signature": "invalid-sig"}
    assert meshulam.verify_meshulam_signature(data, api_key) is False


def test_meshulam_signature_verification_missing():
    api_key = "test-meshulam-secret"
    data = {"transactionId": "12345", "sum": "100", "status": "1"}
    assert meshulam.verify_meshulam_signature(data, api_key) is False


@pytest.mark.asyncio
async def test_get_my_leads_grace_period_active(monkeypatch):
    """Test grace period active header assignment when now < grace_period_ends_at."""
    now = datetime.now(UTC)
    future_time = now + timedelta(hours=12)

    user = User(
        id="uuid-1",
        email="test@example.com",
        subscription_status=SubscriptionStatus.PAST_DUE,
        grace_period_ends_at=future_time,
    )

    response = MagicMock()
    response.headers = {}

    db_session = MagicMock()
    db_session.query.return_value.filter.return_value.options.return_value.options.return_value.order_by.return_value.offset.return_value.limit.return_value.all.return_value = []

    scope = {
        "type": "http",
        "method": "GET",
        "path": "/leads/my",
        "headers": [],
        "query_string": b"",
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }
    request = Request(scope)
    await leads_router.get_my_leads(
        request=request, response=response, limit=50, offset=0, db=db_session, current_user=user
    )

    assert response.headers.get("X-Subscription-Alert") == "grace_period_active"
    assert "X-Grace-Period-Remaining" in response.headers
    assert "X-Data-TTL" not in response.headers


@pytest.mark.asyncio
async def test_get_my_leads_grace_period_expired(monkeypatch):
    """Test X-Data-TTL: 1 header assignment when grace period has expired (now >= grace_period_ends_at)."""
    now = datetime.now(UTC)
    past_time = now - timedelta(hours=1)

    user = User(
        id="uuid-1",
        email="test@example.com",
        subscription_status=SubscriptionStatus.PAST_DUE,
        grace_period_ends_at=past_time,
    )

    response = MagicMock()
    response.headers = {}

    db_session = MagicMock()
    db_session.query.return_value.filter.return_value.options.return_value.options.return_value.order_by.return_value.offset.return_value.limit.return_value.all.return_value = []

    scope = {
        "type": "http",
        "method": "GET",
        "path": "/leads/my",
        "headers": [],
        "query_string": b"",
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }
    request = Request(scope)
    await leads_router.get_my_leads(
        request=request, response=response, limit=50, offset=0, db=db_session, current_user=user
    )

    assert response.headers.get("X-Data-TTL") == "1"
    assert "X-Subscription-Alert" not in response.headers


def test_trial_cutoff_alert_once_with_open_lead_count():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()

    user = User(
        name="Trial User",
        email="trial@example.com",
        hashed_password="pw",
        subscription_status=SubscriptionStatus.TRIAL,
        trial_ends_at=datetime.now(UTC) + timedelta(hours=24),
        personal_whatsapp="+972501234567",
    )
    db.add(user)
    db.flush()
    db.add_all(
        [
            Lead(
                user_id=user.id,
                name="Open A",
                status=LeadStatus.NEW,
            ),
            Lead(
                user_id=user.id,
                name="Open B",
                status=LeadStatus.IN_PROGRESS,
            ),
            Lead(
                user_id=user.id,
                name="Closed",
                status=LeadStatus.CLOSED_WON,
            ),
        ]
    )
    db.commit()

    class FakeRedis:
        def __init__(self):
            self.keys = set()

        def set(self, key, value, ex=None, nx=None):
            if key in self.keys:
                return False
            self.keys.add(key)
            return True

        def close(self):
            return None

    fake_redis = FakeRedis()

    with (
        patch.object(billing_tasks, "SessionLocal", lambda: db),
        patch("redis.from_url", return_value=fake_redis),
        patch(
            "src.modules.integrations.adapters.whatsapp.whatsapp_adapter.send_message",
            return_value=True,
        ) as send_message,
    ):
        first = billing_tasks.send_trial_cutoff_alerts()
        second = billing_tasks.send_trial_cutoff_alerts()

    assert "Sent 1 trial cutoff alerts." in first
    assert "Sent 0 trial cutoff alerts." in second
    send_message.assert_called_once()
    assert "2 active open leads" in send_message.call_args.kwargs["text"]

    db.close()
