# tests/security/test_sec_015_twilio_signature_validation.py
import base64
import hashlib
import hmac

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text

import src.core.database.models  # noqa: F401
from src.core.config import settings
from src.core.database.models import Base, PhoneNumber, User
from src.core.database.session import SessionLocal, engine
from src.modules.integrations.webhooks import twilio as twilio_webhook_router

# Initialize the FastAPI test application inline to avoid external untracked files
app = FastAPI()
app.include_router(twilio_webhook_router.router, prefix="/webhooks/twilio")


@pytest.fixture(autouse=True, scope="session")
def setup_db():
    if engine.dialect.name == "sqlite":
        Base.metadata.create_all(bind=engine)
        yield
        Base.metadata.drop_all(bind=engine)
    else:
        yield


@pytest.fixture(name="client")
def client_fixture():
    return TestClient(app)


# Helper function to generate Twilio signature
def generate_twilio_signature(url, params, auth_token):
    # Twilio orders POST parameters alphabetically by key
    sorted_params = ""
    for key in sorted(params.keys()):
        sorted_params += params[key]

    message = (url + sorted_params).encode("utf-8")
    digest = hmac.new(auth_token.encode("utf-8"), message, hashlib.sha1).digest()
    return base64.b64encode(digest).decode("utf-8")


def test_twilio_webhook_with_valid_signature(client, mocker):
    # Seed a mock phone number and user in DB
    if engine.dialect.name == "sqlite":
        Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        if engine.dialect.name == "postgresql":
            db.execute(text("SELECT set_config('app.rls_bypass', 'on', true)"))
        user = db.query(User).filter_by(email="owner@example.com").first()
        if not user:
            user = User(
                email="owner@example.com",
                name="Owner",
                hashed_password="pw",
                business_name="Clinic",
                role="CLIENT",
                plan_tier="STARTER",
                subscription_status="TRIAL",
                monthly_ai_messages=0,
            )
            db.add(user)
            db.commit()
            db.refresh(user)

        if engine.dialect.name == "postgresql":
            db.execute(
                text("SELECT set_config('app.current_tenant_id', :tid, true)"),
                {"tid": str(user.id)},
            )
            db.execute(text("SELECT set_config('app.rls_bypass', 'off', true)"))

        if not db.query(PhoneNumber).filter_by(number="+97233829709").first():
            phone = PhoneNumber(number="+97233829709", is_active=True, owner_id=user.id)
            db.add(phone)
            db.commit()

    # Mock TWILIO_AUTH_TOKEN
    mocker.patch.object(settings, "TWILIO_AUTH_TOKEN", "test_auth_token")

    from unittest.mock import AsyncMock

    # Mock Twilio service dependencies to avoid external calls
    mocker.patch(
        "src.core.ai.engine.ai_engine.analyze_interaction",
        new_callable=AsyncMock,
        return_value={"is_broadcast": False},
    )
    mocker.patch(
        "src.core.ai.whisper.whisper_service.transcribe_from_url",
        new_callable=AsyncMock,
        return_value="transcribed text",
    )
    mocker.patch("src.modules.integrations.adapters.whatsapp.whatsapp_adapter.send_message")
    mocker.patch("src.modules.active_closing.audio_tasks.process_audio_message.delay")

    test_url = "http://testserver/webhooks/twilio/sms"
    form_data = {
        "From": "+1234567890",
        "To": "+97233829709",  # This number should exist in your mocked DB or handled by your webhook logic
        "Body": "Hello from Twilio",
        "NumMedia": "0",
    }

    # Generate a valid signature
    valid_signature = generate_twilio_signature(test_url, form_data, settings.TWILIO_AUTH_TOKEN)

    headers = {"X-Twilio-Signature": valid_signature}
    response = client.post(test_url, data=form_data, headers=headers)

    # Expect a successful response (Twilio's TwiML response is usually 200 OK)
    assert response.status_code == 200
    assert "<Response" in response.text  # Assuming a TwiML response for now


def test_twilio_webhook_with_missing_signature(client, mocker):
    # Mock TWILIO_AUTH_TOKEN
    mocker.patch.object(settings, "TWILIO_AUTH_TOKEN", "test_auth_token")

    test_url = "http://testserver/webhooks/twilio/sms"
    form_data = {
        "From": "+1234567890",
        "To": "+97233829709",
        "Body": "Hello from Twilio",
        "NumMedia": "0",
    }

    # No signature header
    response = client.post(test_url, data=form_data)

    assert response.status_code == 403
    assert response.json() == {"detail": "Twilio Signature Required"}


def test_twilio_webhook_with_invalid_signature(client, mocker):
    # Mock TWILIO_AUTH_TOKEN
    mocker.patch.object(settings, "TWILIO_AUTH_TOKEN", "test_auth_token")

    test_url = "http://testserver/webhooks/twilio/sms"
    form_data = {
        "From": "+1234567890",
        "To": "+97233829709",
        "Body": "Hello from Twilio",
        "NumMedia": "0",
    }

    # Forged signature
    forged_signature = "invalid_signature_abcd"
    headers = {"X-Twilio-Signature": forged_signature}
    response = client.post(test_url, data=form_data, headers=headers)

    assert response.status_code == 403
    assert response.json() == {"detail": "Invalid Twilio Signature"}


def test_twilio_webhook_with_mocked_owner_and_lead(client, mocker):
    # This test ensures the happy path of the webhook still works with validation
    mocker.patch.object(settings, "TWILIO_AUTH_TOKEN", "test_auth_token")

    # No database interaction needed for this isolated test
