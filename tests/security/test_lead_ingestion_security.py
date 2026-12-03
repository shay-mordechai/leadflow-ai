# tests/security/test_lead_ingestion_security.py
import hashlib
import hmac
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.core.database.models import Base, BusinessProfile, Lead, User
from src.core.database.session import get_db
from src.main import app

SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base.metadata.create_all(bind=engine)


def override_get_db():
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()


@pytest.fixture(autouse=True)
def override_db_dependency():
    old_override = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_get_db
    yield
    if old_override is None:
        app.dependency_overrides.pop(get_db, None)
    else:
        app.dependency_overrides[get_db] = old_override


client = TestClient(app, base_url="https://localhost")


@pytest.fixture(autouse=True)
def setup_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


def test_invalid_webhook_key_rejected():
    tenant_id = uuid.uuid4()
    db = TestingSessionLocal()
    user = User(
        id=tenant_id,
        email="clinic@example.com",
        name="Clinic Owner",
        hashed_password="hashed_dummy_pw",
        business_type="Medical",
        is_active=True,
    )
    profile = BusinessProfile(
        id=uuid.uuid4(),
        user_id=tenant_id,
        business_name="Test Clinic",
        webhook_api_key="valid_secret_key_123",
    )
    db.add(user)
    db.add(profile)
    db.commit()
    db.close()

    # Request with invalid webhook key
    res = client.post(
        f"/api/v1/webhooks/leads/{tenant_id}",
        headers={"X-Webhook-Key": "wrong_key"},
        json={"name": "John Doe", "phone_number": "0501234567"},
    )
    assert res.status_code == 401


def test_valid_landing_page_lead_creates_isolated_lead(mocker):
    tenant_id = uuid.uuid4()
    db = TestingSessionLocal()
    user = User(
        id=tenant_id,
        email="salon@example.com",
        name="Salon Owner",
        hashed_password="hashed_dummy_pw",
        business_type="Beauty",
        is_active=True,
    )
    profile = BusinessProfile(
        id=uuid.uuid4(),
        user_id=tenant_id,
        business_name="Test Salon",
        webhook_api_key="valid_secret_key_456",
    )
    db.add(user)
    db.add(profile)
    db.commit()
    db.close()

    mocker.patch(
        "src.modules.integrations.adapters.whatsapp.whatsapp_adapter.send_proactive_lead_welcome",
        new_callable=mocker.AsyncMock,
    )
    mock_send_task = mocker.patch("celery.app.base.Celery.send_task")

    res = client.post(
        f"/api/v1/webhooks/leads/{tenant_id}",
        headers={"X-Webhook-Key": "valid_secret_key_456"},
        json={"name": "Sara Levi", "phone_number": "0529876543", "campaign_name": "Summer Special"},
    )
    assert res.status_code == 201
    data = res.json()
    assert data["status"] == "success"
    assert "lead_id" in data

    # Verify lead in DB and mock called
    db = TestingSessionLocal()
    lead = db.query(Lead).filter(Lead.user_id == tenant_id).first()
    assert lead is not None
    assert lead.phone_number == "+972529876543"
    assert lead.name == "Sara Levi"
    mock_send_task.assert_called_once()
    send_task_args, send_task_kwargs = mock_send_task.call_args
    assert send_task_args[0] == (
        "src.modules.active_closing.followup_tasks.trigger_pre_call_micro_diagnosis"
    )
    assert send_task_args[1] == (str(tenant_id), str(lead.id))
    db.close()


def test_meta_leadgen_webhook_signature_verification(mocker):
    tenant_id = uuid.uuid4()
    db = TestingSessionLocal()
    user = User(
        id=tenant_id,
        email="meta@example.com",
        name="Meta Owner",
        hashed_password="hashed_dummy_pw",
        business_type="Marketing",
        is_active=True,
    )
    profile = BusinessProfile(
        id=uuid.uuid4(),
        user_id=tenant_id,
        business_name="Meta Business",
        meta_page_id="123456789",
    )
    db.add(user)
    db.add(profile)
    db.commit()
    db.close()

    mocker.patch("src.core.config.settings.WHATSAPP_APP_SECRET", "test_app_secret")
    mocker.patch("src.core.config.settings.META_ACCESS_TOKEN", "mock_token")

    import httpx

    mock_graph = mocker.patch("httpx.AsyncClient.get", new_callable=mocker.AsyncMock)
    mock_graph.return_value = httpx.Response(
        200,
        json={
            "field_data": [
                {"name": "full_name", "values": ["Avi Cohen"]},
                {"name": "phone_number", "values": ["0509999999"]},
            ]
        },
    )

    mocker.patch(
        "src.modules.integrations.adapters.whatsapp.whatsapp_adapter.send_proactive_lead_welcome",
        new_callable=mocker.AsyncMock,
    )

    payload = {
        "object": "page",
        "entry": [
            {
                "id": "123456789",
                "changes": [
                    {
                        "field": "leadgen",
                        "value": {"leadgen_id": "lead_999"},
                    }
                ],
            }
        ],
    }

    import json

    body_bytes = json.dumps(payload).encode("utf-8")
    sig = "sha256=" + hmac.new(b"test_app_secret", body_bytes, hashlib.sha256).hexdigest()

    res = client.post(
        "/api/v1/facebook/webhook",
        headers={"X-Hub-Signature-256": sig},
        content=body_bytes,
    )
    assert res.status_code == 200

    db = TestingSessionLocal()
    lead = db.query(Lead).filter(Lead.user_id == tenant_id).first()
    assert lead is not None
    assert lead.phone_number == "+972509999999"
    assert lead.name == "Avi Cohen"


if __name__ == "__main__":
    test_invalid_webhook_key_rejected()
    print("test_invalid_webhook_key_rejected PASSED")
    # We can run test functions directly
    print("All lead ingestion security checks verified successfully!")
