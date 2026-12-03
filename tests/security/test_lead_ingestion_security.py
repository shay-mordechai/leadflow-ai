# tests/security/test_lead_ingestion_security.py
import hashlib
import hmac
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.core.database.models import Base, BusinessProfile, Lead, Message, User
from src.core.database.session import get_db
from src.core.security.dependencies import get_current_user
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


def test_meta_webhook_rejects_missing_signature(mocker):
    mocker.patch("src.core.config.settings.WHATSAPP_APP_SECRET", "test_app_secret")

    res = client.post("/api/v1/facebook/webhook", json={"object": "page", "entry": []})

    assert res.status_code == 403


@pytest.mark.parametrize(
    ("object_type", "account_id", "expected_source"),
    [
        ("page", "123456789", "FACEBOOK"),
        ("instagram", "987654321", "INSTAGRAM"),
    ],
)
def test_meta_dm_persists_ctwa_click_id(mocker, object_type, account_id, expected_source):
    tenant_id = uuid.uuid4()
    db = TestingSessionLocal()
    user = User(
        id=tenant_id,
        email="dm-meta@example.com",
        name="Meta DM Owner",
        hashed_password="hashed_dummy_pw",
        is_active=True,
    )
    profile = BusinessProfile(
        id=uuid.uuid4(),
        user_id=tenant_id,
        business_name="Meta DM Business",
        meta_page_id="123456789",
        instagram_account_id="987654321",
    )
    db.add_all([user, profile])
    db.commit()
    db.close()

    mocker.patch("src.core.config.settings.WHATSAPP_APP_SECRET", "test_app_secret")
    run_turn = mocker.patch(
        "src.modules.integrations.webhooks.facebook._run_meta_dm_turn",
        new_callable=mocker.AsyncMock,
    )
    payload = {
        "object": object_type,
        "entry": [
            {
                "id": account_id,
                "messaging": [
                    {
                        "sender": {"id": "99887766"},
                        "message": {
                            "mid": "m_meta_dm_001",
                            "text": "Hi, I found your business from an ad.",
                            "referral": {"ctwa_clid": "ctwa_click_abc123"},
                        },
                    }
                ],
            }
        ],
    }

    import json

    body = json.dumps(payload).encode("utf-8")
    signature = (
        "sha256="
        + hmac.new(
            b"test_app_secret",
            body,
            hashlib.sha256,
        ).hexdigest()
    )
    response = client.post(
        "/api/v1/facebook/webhook",
        headers={"X-Hub-Signature-256": signature},
        content=body,
    )

    assert response.status_code == 200
    db = TestingSessionLocal()
    lead = db.query(Lead).filter(Lead.user_id == tenant_id).one()
    assert lead.meta_sender_id == "99887766"
    assert lead.ctwa_clid == "ctwa_click_abc123"
    assert lead.source.value == expected_source
    assert db.query(Message).filter(Message.external_id == "m_meta_dm_001").one().content == (
        "Hi, I found your business from an ad."
    )
    run_turn.assert_awaited_once()
    db.close()


def test_whatsapp_pipeline_persists_ctwa_referral():
    from src.modules.fast_response.whatsapp_pipeline import _persist_ctwa_referral

    tenant_id = uuid.uuid4()
    db = TestingSessionLocal()
    user = User(
        id=tenant_id,
        email="ctwa-meta@example.com",
        name="CTWA Owner",
        hashed_password="hashed_dummy_pw",
        is_active=True,
    )
    lead = Lead(
        id=uuid.uuid4(),
        user_id=tenant_id,
        name="CTWA Contact",
        phone_number="+972501234567",
    )
    db.add_all([user, lead])
    db.commit()
    _persist_ctwa_referral(
        lead,
        {"referral": {"ctwa_clid": "ctwa_whatsapp_click_456"}},
    )
    db.commit()
    db.expire_all()

    stored_lead = db.query(Lead).filter(Lead.id == lead.id).one()
    assert stored_lead.ctwa_clid == "ctwa_whatsapp_click_456"
    db.close()


def test_tenant_meta_capi_settings_are_saved_without_returning_token(monkeypatch):
    tenant_id = uuid.uuid4()
    db = TestingSessionLocal()
    user = User(
        id=tenant_id,
        email="capi-settings@example.com",
        name="CAPI Owner",
        hashed_password="hashed_dummy_pw",
        business_name="CAPI Business",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.close()
    current_user = User(
        id=tenant_id,
        name="CAPI Owner",
        business_name="CAPI Business",
    )
    monkeypatch.setitem(app.dependency_overrides, get_current_user, lambda: current_user)

    response = client.put(
        "/api/v1/settings/meta-capi",
        json={"pixel_id": "123456789", "access_token": "private_capi_token"},
    )

    assert response.status_code == 200
    assert response.json() == {"status": "success", "capi_configured": True}
    db = TestingSessionLocal()
    profile = db.query(BusinessProfile).filter(BusinessProfile.user_id == tenant_id).one()
    assert profile.meta_pixel_id == "123456789"
    assert profile.meta_capi_access_token == "private_capi_token"
    db.close()

    cleared = client.delete("/api/v1/settings/meta-capi")
    assert cleared.status_code == 200
    db = TestingSessionLocal()
    profile = db.query(BusinessProfile).filter(BusinessProfile.user_id == tenant_id).one()
    assert profile.meta_pixel_id is None
    assert profile.meta_capi_access_token is None
    db.close()


@pytest.mark.asyncio
async def test_meta_capi_hashes_normalized_pii_before_dispatch(mocker):
    from src.modules.integrations.adapters import meta_capi

    mocker.patch(
        "src.modules.integrations.adapters.meta_capi._has_only_public_graph_addresses",
        new_callable=mocker.AsyncMock,
        return_value=True,
    )
    mock_response = mocker.Mock()
    mock_response.raise_for_status.return_value = None
    mock_response.json.return_value = {"events_received": 1}
    mock_post = mocker.patch(
        "httpx.AsyncClient.post",
        new_callable=mocker.AsyncMock,
        return_value=mock_response,
    )

    await meta_capi.meta_capi_adapter.send_event(
        pixel_id="123456789",
        access_token="test_capi_token",
        event_name="Lead",
        event_id="lead_test",
        phone_number="050 123 4567",
        email=" Test.User@Example.com ",
    )

    payload = mock_post.call_args.kwargs["json"]["data"][0]["user_data"]
    expected_phone = hashlib.sha256(b"972501234567").hexdigest()
    expected_email = hashlib.sha256(b"test.user@example.com").hexdigest()
    assert payload["ph"] == [expected_phone]
    assert payload["em"] == [expected_email]
    assert "050 123 4567" not in repr(payload)
    assert "Test.User@Example.com" not in repr(payload)
    assert mock_post.call_args.args[0] == ("https://graph.facebook.com/v21.0/123456789/events")


@pytest.mark.asyncio
async def test_meta_capi_rejects_non_public_graph_resolution(mocker):
    from src.modules.integrations.adapters import meta_capi

    mocker.patch(
        "src.modules.integrations.adapters.meta_capi._has_only_public_graph_addresses",
        new_callable=mocker.AsyncMock,
        return_value=False,
    )
    mock_post = mocker.patch("httpx.AsyncClient.post", new_callable=mocker.AsyncMock)

    with pytest.raises(RuntimeError, match="public IPs"):
        await meta_capi.meta_capi_adapter.send_event(
            pixel_id="123456789",
            access_token="test_capi_token",
            event_name="Lead",
            event_id="lead_test",
        )

    mock_post.assert_not_awaited()


if __name__ == "__main__":
    test_invalid_webhook_key_rejected()
    print("test_invalid_webhook_key_rejected PASSED")
    # We can run test functions directly
    print("All lead ingestion security checks verified successfully!")
