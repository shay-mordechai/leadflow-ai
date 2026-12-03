import os
import tempfile
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from src.core.config import settings
from src.core.database.models import (
    CallAnalysis,
    Lead,
    LeadSource,
    PendingApproval,
    PhoneNumber,
    PlanTier,
    User,
)
from src.core.database.session import Base, SessionLocal, engine
from src.core.security.hashing import get_hash
from src.main import app
from src.modules.active_closing.telephony_tasks import (
    dispatch_missed_call_recovery,
    process_post_call_recording,
    send_post_call_whatsapp,
)


@pytest.fixture
def db_session():
    """Provide a database session and clean up test records after each test."""
    if engine.dialect.name == "sqlite":
        Base.metadata.create_all(bind=engine)

    session = SessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def client():
    return TestClient(app, base_url="https://localhost")


@pytest.fixture
def telephony_setup(db_session):
    """Create a test tenant and active business phone number, removing them on teardown."""
    email = "telephony-owner@my-leads.app"
    number = "+972509998877"

    if db_session.bind is not None and db_session.bind.dialect.name == "postgresql":
        db_session.execute(text("SELECT set_config('app.rls_bypass', 'on', true)"))

    # Clean up any leftover records from prior runs
    existing_phone = db_session.query(PhoneNumber).filter(PhoneNumber.number == number).first()
    if existing_phone:
        db_session.delete(existing_phone)
    existing_user = db_session.query(User).filter(User.email == email).first()
    if existing_user:
        db_session.query(PendingApproval).filter(
            PendingApproval.user_id == existing_user.id
        ).delete()
        db_session.query(CallAnalysis).filter(CallAnalysis.user_id == existing_user.id).delete()
        db_session.delete(existing_user)
    db_session.commit()

    user = User(
        email=email,
        hashed_password=get_hash("StrongPass123!"),
        name="Telephony Owner",
        business_name="Telephony Clinic",
        business_type="clinic",
        plan_tier=PlanTier.PRO,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    if db_session.bind is not None and db_session.bind.dialect.name == "postgresql":
        db_session.execute(
            text("SELECT set_config('app.current_tenant_id', :tid, true)"),
            {"tid": str(user.id)},
        )

    phone = PhoneNumber(
        number=number,
        country_code="IL",
        provider="twilio",
        provider_id="PN_test_123",
        is_active=True,
        owner_id=user.id,
    )
    db_session.add(phone)
    db_session.commit()
    if db_session.bind is not None and db_session.bind.dialect.name == "postgresql":
        db_session.execute(
            text("SELECT set_config('app.current_tenant_id', :tid, true)"),
            {"tid": str(user.id)},
        )
    db_session.refresh(phone)

    yield user, phone

    if db_session.bind is not None and db_session.bind.dialect.name == "postgresql":
        db_session.execute(text("SELECT set_config('app.rls_bypass', 'on', true)"))

    db_session.query(PendingApproval).filter(PendingApproval.user_id == user.id).delete()
    db_session.query(CallAnalysis).filter(CallAnalysis.user_id == user.id).delete()
    db_session.delete(phone)
    db_session.delete(user)
    db_session.commit()


def test_telephony_missing_signature_rejected(client, telephony_setup, monkeypatch):
    monkeypatch.setattr(settings, "TWILIO_AUTH_TOKEN", "mock_auth_token_secret")
    payload = {
        "call_sid": "CA_test_sig_123",
        "from_number": "+972501112233",
        "to_number": "+972509998877",
        "recording_url": "https://api.twilio.com/2010-04-01/Accounts/AC123/Recordings/RE123.wav",
    }
    response = client.post("/api/v1/webhooks/telephony/post-call", json=payload)
    assert response.status_code == 403
    assert "Signature" in response.text or "Forbidden" in response.text


def test_telephony_webhook_idempotency(client, telephony_setup, monkeypatch):
    monkeypatch.setattr(settings, "TWILIO_AUTH_TOKEN", "")

    payload = {
        "call_sid": "CA_duplicate_sid_999",
        "from_number": "+972501112233",
        "to_number": "+972509998877",
        "recording_url": "https://api.twilio.com/2010-04-01/Accounts/AC123/Recordings/RE999.wav",
    }

    with (
        patch(
            "src.modules.integrations.webhooks.telephony.check_and_claim_idempotency",
            side_effect=[True, False],
        ),
        patch(
            "src.modules.integrations.webhooks.telephony.process_post_call_recording.delay"
        ) as mock_delay,
    ):
        response1 = client.post("/api/v1/webhooks/telephony/post-call", json=payload)
        assert response1.status_code == 200
        assert mock_delay.call_count == 1

        response2 = client.post("/api/v1/webhooks/telephony/post-call", json=payload)
        assert response2.status_code == 200
        assert response2.json().get("deduplicated") == "true"
        assert mock_delay.call_count == 1


@pytest.mark.parametrize("signature", [None, "invalid-signature"])
def test_call_status_rejects_missing_or_invalid_signature(
    client, telephony_setup, monkeypatch, signature
):
    monkeypatch.setattr(settings, "TWILIO_AUTH_TOKEN", "mock_auth_token_secret")
    headers = {"X-Twilio-Signature": signature} if signature else {}
    response = client.post(
        "/api/v1/webhooks/telephony/call-status",
        json={
            "CallSid": "CA_call_status_unsigned",
            "From": "+972501112233",
            "To": "+972509998877",
            "CallStatus": "no-answer",
            "Direction": "inbound",
        },
        headers=headers,
    )
    assert response.status_code == 403


def test_call_status_normalizes_and_deduplicates_by_call_sid(client, telephony_setup, monkeypatch):
    monkeypatch.setattr(settings, "TWILIO_AUTH_TOKEN", "mock_auth_token_secret")
    payload = {
        "CallSid": "CA_missed_call_dedup",
        "From": "050 111 2233",
        "To": "+972509998877",
        "CallStatus": "no-answer",
        "Direction": "inbound",
    }

    with (
        patch(
            "src.modules.integrations.webhooks.telephony.validate_twilio_signature",
            new=AsyncMock(return_value=True),
        ),
        patch(
            "src.modules.integrations.webhooks.telephony.call_status_redis_client.set",
            new=AsyncMock(side_effect=[True, None]),
        ) as mock_set,
        patch(
            "src.modules.integrations.webhooks.telephony.dispatch_missed_call_recovery.apply_async"
        ) as mock_dispatch,
    ):
        response1 = client.post(
            "/api/v1/webhooks/telephony/call-status",
            json=payload,
            headers={"X-Twilio-Signature": "test-signature"},
        )
        response2 = client.post(
            "/api/v1/webhooks/telephony/call-status",
            json=payload,
            headers={"X-Twilio-Signature": "test-signature"},
        )

    assert response1.status_code == 200
    assert response2.status_code == 200
    assert response2.json()["deduplicated"] == "true"
    assert mock_set.call_args_list[0].args == (
        "webhook:idempotency:telephony:call-status:CA_missed_call_dedup",
        "1",
    )
    assert mock_set.call_args_list[0].kwargs == {"ex": 86400, "nx": True}
    mock_dispatch.assert_called_once_with(
        args=[
            str(telephony_setup[0].id),
            "+972501112233",
            "CA_missed_call_dedup",
        ],
        queue="realtime_chat",
        priority=0,
    )


@pytest.mark.parametrize(
    ("call_status", "should_dispatch"),
    [
        ("no-answer", True),
        ("busy", True),
        ("canceled", True),
        ("completed", False),
    ],
)
def test_call_status_dispatches_only_unanswered_inbound_calls(
    client, telephony_setup, monkeypatch, call_status, should_dispatch
):
    monkeypatch.setattr(settings, "TWILIO_AUTH_TOKEN", "mock_auth_token_secret")
    with (
        patch(
            "src.modules.integrations.webhooks.telephony.validate_twilio_signature",
            new=AsyncMock(return_value=True),
        ),
        patch(
            "src.modules.integrations.webhooks.telephony.call_status_redis_client.set",
            new=AsyncMock(return_value=True),
        ),
        patch(
            "src.modules.integrations.webhooks.telephony.dispatch_missed_call_recovery.apply_async"
        ) as mock_dispatch,
    ):
        response = client.post(
            "/api/v1/webhooks/telephony/call-status",
            json={
                "CallSid": f"CA_status_{call_status}",
                "From": "+972501112233",
                "To": "+972509998877",
                "CallStatus": call_status,
                "Direction": "inbound",
            },
            headers={"X-Twilio-Signature": "test-signature"},
        )

    assert response.status_code == 200
    assert mock_dispatch.called is should_dispatch


def test_missed_call_task_upserts_telephony_lead_and_sends_template(db_session, telephony_setup):
    user, _ = telephony_setup
    db_session.rollback()

    with patch(
        "src.modules.active_closing.telephony_tasks.whatsapp_adapter.send_template_message",
        return_value=True,
    ) as mock_send:
        result = dispatch_missed_call_recovery.run(
            tenant_id=str(user.id),
            caller_number="+972501112233",
            call_sid="CA_task_missed_call",
        )

    lead = (
        db_session.query(Lead)
        .filter(Lead.user_id == user.id, Lead.phone_number == "+972501112233")
        .one()
    )
    assert result == "Success"
    assert lead.source == LeadSource.TELEPHONY
    mock_send.assert_called_once_with(
        to_phone="+972501112233",
        template_name=settings.WHATSAPP_DIAGNOSTIC_TEMPLATE,
        language_code="he",
        body_params=["Caller 2233", "מה רצית לברר? נשמח לעזור לך.", "Telephony Clinic"],
        access_token=None,
    )


@pytest.mark.asyncio
async def test_call_copilot_routing_to_pending_approval(db_session, telephony_setup):
    user, phone = telephony_setup
    from src.modules.active_closing.call_copilot_service import call_copilot_service

    mock_analysis_result = {
        "call_summary": "Customer discussed pricing and custom discounts for the clinic program.",
        "requires_human_approval": True,
        "confidence_score": 0.75,
        "should_send_whatsapp": True,
        "whatsapp_topic": "מחירים והנחות",
        "whatsapp_answer": "נשמח לספק הנחת כמות מותאמת אישית.",
        "diagnostic_followup_questions": ["מהו תקציב היעד שלך?"],
        "unresolved_question": "מה המחיר המדויק?",
    }

    with (
        patch(
            "src.core.ai.engine.ai_engine.analyze_interaction",
            new=AsyncMock(return_value=mock_analysis_result),
        ),
        patch(
            "src.modules.active_closing.call_copilot_service.retrieve_relevant_chunks",
            new=AsyncMock(return_value=[]),
        ),
    ):
        analysis = await call_copilot_service.analyze_and_route_call(
            db=db_session,
            tenant_id=str(user.id),
            call_sid="CA_hitl_test_123",
            from_number="+972502223344",
            to_number=phone.number,
            transcript="שלום, כמה עולה השירות שלכם והאם יש הנחת כמויות?",
        )

        assert analysis.status == "PENDING_APPROVAL"
        assert analysis.requires_human_approval is True

        approval = (
            db_session.query(PendingApproval).filter(PendingApproval.user_id == user.id).first()
        )
        assert approval is not None
        assert approval.action_type == "POST_CALL_WHATSAPP"
        assert approval.status == "PENDING"


@pytest.mark.asyncio
async def test_call_copilot_scheduling_delayed_whatsapp(db_session, telephony_setup):
    user, phone = telephony_setup
    from src.modules.active_closing.call_copilot_service import call_copilot_service

    mock_analysis_result = {
        "call_summary": "General inquiry regarding clinic operating hours.",
        "requires_human_approval": False,
        "confidence_score": 0.95,
        "should_send_whatsapp": True,
        "whatsapp_topic": "שעות פעילות",
        "whatsapp_answer": "אנחנו פתוחים בימים א'-ה' בין השעות 9:00 ל-18:00.",
        "diagnostic_followup_questions": ["באילו ימים נוח לך להגיע?"],
        "unresolved_question": None,
    }

    with (
        patch(
            "src.core.ai.engine.ai_engine.analyze_interaction",
            new=AsyncMock(return_value=mock_analysis_result),
        ),
        patch(
            "src.modules.active_closing.call_copilot_service.retrieve_relevant_chunks",
            new=AsyncMock(return_value=[]),
        ),
        patch(
            "src.modules.active_closing.telephony_tasks.send_post_call_whatsapp.apply_async"
        ) as mock_apply_async,
    ):
        analysis = await call_copilot_service.analyze_and_route_call(
            db=db_session,
            tenant_id=str(user.id),
            call_sid="CA_whatsapp_schedule_456",
            from_number="+972503334455",
            to_number=phone.number,
            transcript="שלום, באיזה שעות אתם פתוחים?",
        )

        assert analysis.status == "WHATSAPP_SCHEDULED"
        assert analysis.requires_human_approval is False
        assert analysis.confidence_score >= 0.85
        assert mock_apply_async.call_count == 1
        _, kwargs = mock_apply_async.call_args
        assert kwargs.get("countdown") == 120


def test_post_call_outside_window_dispatches_utility_template():
    with (
        patch(
            "src.modules.active_closing.telephony_tasks._is_within_whatsapp_service_window",
            return_value=(False, "Dana", "Salon"),
        ),
        patch(
            "src.modules.active_closing.telephony_tasks.whatsapp_adapter.send_proactive_lead_welcome",
            return_value=True,
        ) as mock_welcome,
        patch(
            "src.modules.active_closing.telephony_tasks.whatsapp_adapter.send_message"
        ) as mock_text,
        patch(
            "src.modules.active_closing.telephony_tasks._update_call_analysis_status"
        ) as mock_status,
    ):
        result = send_post_call_whatsapp.run(
            tenant_id="00000000-0000-0000-0000-000000000001",
            to_phone="+972501112233",
            topic="Booking",
            answer="Available tomorrow.",
            call_sid="CA_template_followup",
        )

    assert result == "Success"
    mock_welcome.assert_called_once_with(
        to_phone="+972501112233",
        lead_name="Dana",
        business_name="Salon",
    )
    mock_text.assert_not_called()
    mock_status.assert_called_once_with(
        "00000000-0000-0000-0000-000000000001",
        "CA_template_followup",
        "WHATSAPP_SENT",
    )


def test_post_call_inside_window_dispatches_free_form_text():
    with (
        patch(
            "src.modules.active_closing.telephony_tasks._is_within_whatsapp_service_window",
            return_value=(True, "Dana", "Salon"),
        ),
        patch(
            "src.modules.active_closing.telephony_tasks.whatsapp_adapter.send_message",
            return_value=True,
        ) as mock_text,
        patch(
            "src.modules.active_closing.telephony_tasks.whatsapp_adapter.send_proactive_lead_welcome"
        ) as mock_welcome,
        patch("src.modules.active_closing.telephony_tasks._update_call_analysis_status"),
    ):
        result = send_post_call_whatsapp.run(
            tenant_id="00000000-0000-0000-0000-000000000001",
            to_phone="+972501112233",
            topic="Booking",
            answer="Available tomorrow.",
            call_sid="CA_text_followup",
        )

    assert result == "Success"
    mock_text.assert_called_once()
    mock_welcome.assert_not_called()


def test_temp_audio_file_cleanup_on_exception():
    """Verify process_post_call_recording deletes its temp audio file even when Whisper crashes."""
    created_paths: list[str] = []
    real_named_temp = tempfile.NamedTemporaryFile

    def _tracking_temp(*args, **kwargs):
        f = real_named_temp(*args, **kwargs)
        created_paths.append(f.name)
        return f

    async def _fake_aiter_bytes():
        yield b"RIFF....WAVEfmt "

    mock_response = MagicMock()
    mock_response.headers = {"content-type": "audio/wav"}
    mock_response.raise_for_status = MagicMock()
    mock_response.aiter_bytes = _fake_aiter_bytes

    mock_stream_cm = MagicMock()
    mock_stream_cm.__aenter__ = AsyncMock(return_value=mock_response)
    mock_stream_cm.__aexit__ = AsyncMock(return_value=None)

    mock_client = MagicMock()
    mock_client.stream = MagicMock(return_value=mock_stream_cm)
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)

    with (
        patch(
            "src.modules.active_closing.telephony_tasks.tempfile.NamedTemporaryFile",
            side_effect=_tracking_temp,
        ),
        patch(
            "src.modules.active_closing.telephony_tasks.httpx.AsyncClient", return_value=mock_client
        ),
        patch(
            "src.modules.active_closing.telephony_tasks.whisper_service.transcribe_local_file",
            new=AsyncMock(side_effect=RuntimeError("Whisper crash")),
        ),
        patch.object(
            process_post_call_recording, "retry", side_effect=RuntimeError("Retry triggered")
        ),
        pytest.raises(RuntimeError, match="Retry triggered"),
    ):
        process_post_call_recording.run(
            tenant_id="00000000-0000-0000-0000-000000000001",
            call_sid="CA_cleanup_test",
            from_number="+972501112233",
            to_number="+972509998877",
            recording_url="https://api.twilio.com/2010-04-01/Accounts/AC123/Recordings/RE_clean.wav",
        )

    assert len(created_paths) == 1
    assert not os.path.exists(created_paths[0])
