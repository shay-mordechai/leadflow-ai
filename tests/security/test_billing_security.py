"""Security, idempotency, and RLS validation tests for Stage 2 Billing and Onboarding."""

import hashlib
import hmac
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.core.database.models import (
    AuditLog,
    KnowledgeDocument,
    PaymentTransaction,
    PlanTier,
    SubscriptionStatus,
    User,
)
from src.core.database.session import Base, get_db
from src.core.security.dependencies import get_current_user
from src.core.security.hashing import get_hash
from src.main import app
from src.modules.integrations.webhooks import meshulam

SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"


@pytest.fixture(scope="module")
def db_engine():
    engine = create_engine(
        SQLALCHEMY_DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="function")
def db_session(db_engine):
    testing_session_local = sessionmaker(autocommit=False, autoflush=False, bind=db_engine)
    db = testing_session_local()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(scope="function")
def tenant_user(db_session):
    db_session.query(PaymentTransaction).delete()
    db_session.query(KnowledgeDocument).delete()
    db_session.query(AuditLog).delete()
    db_session.query(User).delete()
    db_session.commit()

    user = User(
        email="onboarding-tenant@my-leads.app",
        hashed_password=get_hash("StrongPass123!"),
        name="Onboarding Test Owner",
        business_name="Test Clinic",
        business_type="clinic",
        plan_tier=PlanTier.FREE,
        subscription_status=SubscriptionStatus.TRIAL,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture(autouse=True)
def override_db_dependency(db_engine):
    testing_session_local = sessionmaker(autocommit=False, autoflush=False, bind=db_engine)

    def override_get_db():
        db = testing_session_local()
        try:
            yield db
        finally:
            db.close()

    old_override = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_get_db
    yield
    if old_override is None:
        app.dependency_overrides.pop(get_db, None)
    else:
        app.dependency_overrides[get_db] = old_override


@pytest.fixture(scope="function")
def client(tenant_user):
    def override_get_current_user():
        return tenant_user

    old_override = app.dependency_overrides.get(get_current_user)
    app.dependency_overrides[get_current_user] = override_get_current_user
    with TestClient(app, base_url="https://localhost") as c:
        yield c
    if old_override is None:
        app.dependency_overrides.pop(get_current_user, None)
    else:
        app.dependency_overrides[get_current_user] = old_override


def test_forged_meshulam_webhook_rejected(client, db_session, tenant_user):
    """Test that forged or invalid Meshulam webhook signature returns 403 Forbidden and does not upgrade subscription."""
    with patch.object(meshulam.settings, "MESHULAM_API_KEY", "secret-key"):
        response = client.post(
            "/webhooks/meshulam/notify",
            data={
                "transactionId": "txn_forged_123",
                "sum": "199",
                "status": "1",
                "customField1": str(tenant_user.id),
                "signature": "invalid_forged_signature",
            },
        )
    assert response.status_code == 403
    db_session.refresh(tenant_user)
    assert tenant_user.plan_tier == PlanTier.FREE
    assert tenant_user.subscription_status == SubscriptionStatus.TRIAL


def test_meshulam_webhook_idempotency(client, db_session, tenant_user):
    """Test that replaying the same verified transactionId does not duplicate upgrades or payment transactions."""
    api_key = "secret-key"
    txn_id = "txn_id_999"
    data_str = f"{txn_id}1991"
    valid_sig = hmac.new(api_key.encode(), data_str.encode(), hashlib.sha256).hexdigest()

    with patch.object(meshulam.settings, "MESHULAM_API_KEY", api_key):
        res1 = client.post(
            "/webhooks/meshulam/notify",
            data={
                "transactionId": txn_id,
                "sum": "199",
                "status": "1",
                "customField1": str(tenant_user.id),
                "signature": valid_sig,
            },
        )
        assert res1.status_code == 200

        db_session.refresh(tenant_user)
        assert tenant_user.plan_tier == PlanTier.PRO
        assert tenant_user.subscription_status == SubscriptionStatus.ACTIVE

        res2 = client.post(
            "/webhooks/meshulam/notify",
            data={
                "transactionId": txn_id,
                "sum": "199",
                "status": "1",
                "customField1": str(tenant_user.id),
                "signature": valid_sig,
            },
        )
        assert res2.status_code == 200
        assert res2.json() == {"status": "ok", "message": "Already processed"}

    tx_count = (
        db_session.query(PaymentTransaction)
        .filter(PaymentTransaction.transaction_id == txn_id)
        .count()
    )
    assert tx_count == 1


def test_meshulam_webhook_auto_assigns_phone_number(client, db_session, tenant_user):
    """Test that successful Meshulam webhook automatically assigns an available phone number if tenant has none."""
    assert tenant_user.assigned_phone_number is None

    api_key = "secret-key"
    txn_id = "txn_phone_123"
    data_str = f"{txn_id}1991"
    valid_sig = hmac.new(api_key.encode(), data_str.encode(), hashlib.sha256).hexdigest()

    with (
        patch.object(meshulam.settings, "MESHULAM_API_KEY", api_key),
        patch(
            "src.modules.integrations.webhooks.meshulam.number_aggregator.find_cheapest_number",
            return_value={"number": "+972501234567", "provider": "twilio", "price_monthly": 10.0},
        ),
        patch(
            "src.modules.integrations.webhooks.meshulam.number_aggregator.provision_number",
            return_value="PN_mock_sid",
        ),
    ):
        response = client.post(
            "/webhooks/meshulam/notify",
            data={
                "transactionId": txn_id,
                "sum": "199",
                "status": "1",
                "customField1": str(tenant_user.id),
                "signature": valid_sig,
            },
        )
        assert response.status_code == 200

    db_session.refresh(tenant_user)
    assert tenant_user.plan_tier == PlanTier.PRO
    assert tenant_user.subscription_status == SubscriptionStatus.ACTIVE
    assert tenant_user.assigned_phone_number == "+972501234567"

    audit = (
        db_session.query(AuditLog)
        .filter(AuditLog.user_id == str(tenant_user.id), AuditLog.action == "SUBSCRIPTION_PAID")
        .first()
    )
    assert audit is not None
    assert audit.details.get("assigned_number") == "+972501234567"


def test_meshulam_webhook_provisioning_fallback_when_no_numbers(client, db_session, tenant_user):
    """Test that payment succeeds and upgrades subscription even if no phone numbers are available for auto-provisioning."""
    assert tenant_user.assigned_phone_number is None

    api_key = "secret-key"
    txn_id = "txn_nofail_456"
    data_str = f"{txn_id}1991"
    valid_sig = hmac.new(api_key.encode(), data_str.encode(), hashlib.sha256).hexdigest()

    with (
        patch.object(meshulam.settings, "MESHULAM_API_KEY", api_key),
        patch(
            "src.modules.integrations.webhooks.meshulam.number_aggregator.find_cheapest_number",
            return_value=None,
        ),
    ):
        response = client.post(
            "/webhooks/meshulam/notify",
            data={
                "transactionId": txn_id,
                "sum": "199",
                "status": "1",
                "customField1": str(tenant_user.id),
                "signature": valid_sig,
            },
        )
        assert response.status_code == 200

    db_session.refresh(tenant_user)
    assert tenant_user.plan_tier == PlanTier.PRO
    assert tenant_user.subscription_status == SubscriptionStatus.ACTIVE
    assert tenant_user.assigned_phone_number is None


def test_grow_webhook_auto_assigns_phone_number(client, db_session, tenant_user):
    """Test that Grow payment webhook automatically assigns phone number upon activation."""
    assert tenant_user.assigned_phone_number is None

    with (
        patch(
            "src.modules.integrations.webhooks.billing.checkout.number_aggregator.find_cheapest_number",
            return_value={"number": "+972507778888", "provider": "twilio", "price_monthly": 10.0},
        ),
        patch(
            "src.modules.integrations.webhooks.billing.checkout.number_aggregator.provision_number",
            return_value="PN_grow_sid",
        ),
    ):
        response = client.post(
            "/api/v1/billing/webhook/grow",
            data={
                "status": "1",
                "custom_field_1": str(tenant_user.id),
                "transaction_id": "txn_grow_789",
                "sum": "199",
            },
        )
        assert response.status_code == 200

    db_session.refresh(tenant_user)
    assert tenant_user.plan_tier == PlanTier.PRO
    assert tenant_user.subscription_status == SubscriptionStatus.ACTIVE
    assert tenant_user.assigned_phone_number == "+972507778888"


def test_zero_cost_coupon_auto_assigns_phone_number(client, db_session, tenant_user):
    """Test that 100% discount coupon activation automatically assigns a phone number."""
    assert tenant_user.assigned_phone_number is None

    with (
        patch(
            "src.modules.integrations.webhooks.billing.checkout.number_aggregator.find_cheapest_number",
            return_value={"number": "+972509990000", "provider": "twilio", "price_monthly": 10.0},
        ),
        patch(
            "src.modules.integrations.webhooks.billing.checkout.number_aggregator.provision_number",
            return_value="PN_coupon_sid",
        ),
    ):
        response = client.post(
            "/api/v1/billing/apply-coupon",
            json={
                "plan": "PRO",
                "coupon_code": "FREE100",
            },
        )
        assert response.status_code == 200
        assert response.json()["assigned_phone_number"] == "+972509990000"

    db_session.refresh(tenant_user)
    assert tenant_user.plan_tier == PlanTier.PRO
    assert tenant_user.subscription_status == SubscriptionStatus.ACTIVE
    assert tenant_user.assigned_phone_number == "+972509990000"


def test_onboarding_knowledge_ingestion_strictly_business_facts(client, db_session, tenant_user):
    """Test that onboarding knowledge ingestion strictly writes with category="business_facts" under tenant RLS context."""
    res = client.post(
        "/api/v1/onboarding/knowledge",
        json={
            "services_and_prices": "Laser hair removal - 500 NIS, Facial - 300 NIS",
            "faqs": "Free parking available.",
            "cancellation_rules": "Cancel 24h prior.",
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["status"] == "success"

    doc = (
        db_session.query(KnowledgeDocument)
        .filter(KnowledgeDocument.user_id == str(tenant_user.id))
        .first()
    )
    assert doc is not None
    assert doc.category == "business_facts"
    assert str(doc.user_id) == str(tenant_user.id)
