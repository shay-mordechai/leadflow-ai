from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException
from starlette.requests import Request

from src.core.database.models import AIAgent, Integration, PhoneNumber
from src.core.security.encryption import protector
from src.core.security.validation import normalize_e164
from src.modules.integrations.adapters import meta_oauth
from src.modules.integrations.webhooks.whatsapp import (
    _handle_coexistence_echo,
    _is_human_mobile_echo,
    _process_payload_with_coexistence,
)


@pytest.mark.asyncio
async def test_graph_exchange_rejects_non_allowlisted_destination(monkeypatch):
    monkeypatch.setattr(meta_oauth, "GRAPH_ORIGIN", "https://evil.example")
    monkeypatch.setenv("FACEBOOK_CLIENT_ID", "test-app-id")
    monkeypatch.setenv("FACEBOOK_CLIENT_SECRET", "test-app-secret")

    with pytest.raises(HTTPException) as exc:
        await meta_oauth.exchange_authorization_code("short-code")

    assert exc.value.status_code == 400


def test_access_token_is_encrypted_at_rest(monkeypatch):
    monkeypatch.setattr(protector, "_cipher", Fernet(Fernet.generate_key()))
    encrypted = protector.encrypt("meta-system-user-token")

    assert encrypted
    assert encrypted != "meta-system-user-token"
    assert protector.decrypt(encrypted) == "meta-system-user-token"


@pytest.mark.asyncio
async def test_phone_number_registration_normalizes_e164(monkeypatch):
    class MockResponse:
        status_code = 200

        @staticmethod
        def json():
            return {"display_phone_number": "054-123-4567"}

    class MockClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def get(self, *_args, **_kwargs):
            return MockResponse()

    monkeypatch.setattr(meta_oauth.httpx, "AsyncClient", lambda **_kwargs: MockClient())

    assert await meta_oauth.fetch_phone_number("phone-id", "token") == normalize_e164(
        "054-123-4567"
    )
    assert normalize_e164("054-123-4567") == "+972541234567"


@pytest.mark.asyncio
async def test_embedded_signup_stores_encrypted_token_and_registers_phone(monkeypatch):
    class FakeQuery:
        def __init__(self, model):
            self.model = model

        def filter(self, *_args):
            return self

        def first(self):
            return None

    class FakeDB:
        def __init__(self):
            self.added = []

        def query(self, model):
            return FakeQuery(model)

        def add(self, item):
            self.added.append(item)

        def flush(self):
            return None

        def commit(self):
            return None

        def refresh(self, _item):
            return None

    async def exchange(_code):
        return "raw-meta-token"

    async def subscribe(_waba_id, _token):
        return None

    async def phone(_phone_number_id, _token):
        return "+972541234567"

    monkeypatch.setattr(protector, "_cipher", Fernet(Fernet.generate_key()))
    monkeypatch.setattr(meta_oauth, "exchange_authorization_code", exchange)
    monkeypatch.setattr(meta_oauth, "subscribe_waba_to_app", subscribe)
    monkeypatch.setattr(meta_oauth, "fetch_phone_number", phone)
    db = FakeDB()
    user = SimpleNamespace(id="tenant-uuid", business_profile=None)
    request = Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/v1/integrations/meta/embedded-signup",
            "headers": [],
            "client": ("127.0.0.1", 8000),
        }
    )

    response = await meta_oauth.embedded_signup(
        meta_oauth.EmbeddedSignupRequest(
            code="one-time-code",
            waba_id="waba-123",
            phone_number_id="phone-456",
        ),
        request,
        db,
        user,
    )

    phone_record = next(item for item in db.added if isinstance(item, PhoneNumber))
    integration = next(item for item in db.added if isinstance(item, Integration))
    assert response["phone_number"] == "+972541234567"
    assert phone_record.number == "+972541234567"
    assert integration.access_token != "raw-meta-token"
    assert protector.decrypt(integration.access_token) == "raw-meta-token"
    assert not any(isinstance(item, AIAgent) for item in db.added)


def test_coexistence_echo_pauses_bot_and_records_human_message():
    db = MagicMock()
    db.bind = None
    lead = MagicMock(bot_active=True, requires_human=False)
    user = MagicMock(id="tenant-id")

    change = {"field": "smb_message_echoes", "value": {}}
    message = {
        "id": "wamid.echo",
        "type": "text",
        "from": "972501234567",
        "to": "972541234567",
        "text": {"body": "I am taking over this chat"},
    }

    assert _is_human_mobile_echo(change, message)
    db.query.return_value.filter.return_value.first.return_value = None

    with (
        patch(
            "src.modules.integrations.webhooks.whatsapp._resolve_tenant",
            return_value=(user, MagicMock()),
        ),
        patch(
            "src.modules.integrations.webhooks.whatsapp._resolve_or_create_lead",
            return_value=lead,
        ),
        patch(
            "src.core.security.idempotency.check_and_claim_idempotency",
            return_value=True,
        ),
    ):
        result = _handle_coexistence_echo(db, {"display_phone_number": "972501234567"}, message)

    assert result == "human_echo_recorded"
    assert lead.bot_active is False
    assert lead.requires_human is True
    db.add.assert_called_once()


@pytest.mark.asyncio
async def test_human_echo_is_removed_before_ai_pipeline():
    db = MagicMock()
    payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "changes": [
                    {
                        "field": "smb_message_echoes",
                        "value": {
                            "metadata": {"phone_number_id": "business-phone"},
                            "messages": [{"id": "echo-2", "type": "text"}],
                        },
                    }
                ]
            }
        ],
    }

    with (
        patch(
            "src.modules.integrations.webhooks.whatsapp.SessionLocal",
            return_value=db,
        ),
        patch(
            "src.modules.integrations.webhooks.whatsapp._handle_coexistence_echo",
            return_value="human_echo_recorded",
        ),
        patch(
            "src.modules.integrations.webhooks.whatsapp.process_whatsapp_message",
            new_callable=AsyncMock,
        ) as process_message,
    ):
        await _process_payload_with_coexistence(payload)

    db.commit.assert_called_once()
    filtered_messages = process_message.await_args.args[0]["entry"][0]["changes"][0]["value"][
        "messages"
    ]
    assert filtered_messages == []
