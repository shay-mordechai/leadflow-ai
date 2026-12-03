# tests/test_lead_warming_lifecycle.py
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from src.core.database.models import Appointment, CallAnalysis, Lead, PlanTier, User
from src.core.database.session import (
    Base,
    SessionLocal,
    engine,
    reset_current_tenant_context,
    set_current_tenant_context,
)
from src.core.security.hashing import get_hash
from src.main import app
from src.modules.active_closing.followup_tasks import (
    send_personalized_appointment_reminders,
    send_post_call_value_drop,
)
from src.modules.active_closing.lead_warming_service import (
    calculate_two_concrete_slots,
    generate_pre_call_brief,
    match_booking_slot_reply,
    trigger_pre_call_micro_diagnosis,
)


@pytest.fixture
def db_session():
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
def lifecycle_setup(db_session):
    email = "lifecycle-owner@leadflow.ai"
    if db_session.bind is not None and db_session.bind.dialect.name == "postgresql":
        db_session.execute(text("SELECT set_config('app.rls_bypass', 'on', true)"))

    existing_user = db_session.query(User).filter(User.email == email).first()
    if existing_user:
        db_session.query(Appointment).filter(Appointment.user_id == existing_user.id).delete()
        db_session.query(CallAnalysis).filter(CallAnalysis.user_id == existing_user.id).delete()
        db_session.query(Lead).filter(Lead.user_id == existing_user.id).delete()
        db_session.delete(existing_user)
    db_session.commit()
    if db_session.bind is not None and db_session.bind.dialect.name == "postgresql":
        db_session.execute(text("SELECT set_config('app.rls_bypass', 'on', true)"))

    user = User(
        email=email,
        hashed_password=get_hash("Pass123!"),
        name="Lifecycle Owner",
        business_name="Consulting Pro",
        business_type="consulting",
        plan_tier=PlanTier.PRO,
    )
    db_session.add(user)
    db_session.commit()
    if db_session.bind is not None and db_session.bind.dialect.name == "postgresql":
        db_session.execute(
            text("SELECT set_config('app.current_tenant_id', :tid, true)"),
            {"tid": str(user.id)},
        )
    db_session.refresh(user)

    lead = Lead(
        user_id=user.id,
        name="Test Lead",
        phone_number="+972501234567",
        source="LANDING_PAGE",
        status="NEW",
    )
    db_session.add(lead)
    db_session.commit()
    if db_session.bind is not None and db_session.bind.dialect.name == "postgresql":
        db_session.execute(
            text("SELECT set_config('app.current_tenant_id', :tid, true)"),
            {"tid": str(user.id)},
        )
    db_session.refresh(lead)

    tenant_token = set_current_tenant_context(str(user.id))
    try:
        if db_session.bind is not None and db_session.bind.dialect.name == "postgresql":
            db_session.execute(
                text("SELECT set_config('app.current_tenant_id', :tid, true)"),
                {"tid": str(user.id)},
            )
        yield user, lead
    finally:
        reset_current_tenant_context(tenant_token)

    if db_session.bind is not None and db_session.bind.dialect.name == "postgresql":
        db_session.execute(text("SELECT set_config('app.rls_bypass', 'on', true)"))
    db_session.query(Appointment).filter(Appointment.user_id == user.id).delete()
    db_session.query(CallAnalysis).filter(CallAnalysis.user_id == user.id).delete()
    db_session.query(Lead).filter(Lead.user_id == user.id).delete()
    db_session.delete(user)
    db_session.commit()


@pytest.mark.asyncio
async def test_pre_call_micro_diagnosis_flow(db_session, lifecycle_setup):
    user, lead = lifecycle_setup
    with (
        patch(
            "src.modules.active_closing.lead_warming_service.retrieve_relevant_chunks",
            new=AsyncMock(return_value=[MagicMock(content="Sample knowledge chunk")]),
        ),
        patch(
            "src.core.ai.engine.ai_engine.analyze_interaction",
            new=AsyncMock(return_value={"question": "מהו האתגר המרכזי בעסק שלך?"}),
        ),
        patch(
            "src.modules.integrations.adapters.whatsapp.whatsapp_adapter.send_template_message",
            return_value=True,
        ),
    ):
        success = await trigger_pre_call_micro_diagnosis(str(user.id), str(lead.id))
        assert success is True

        db_session.refresh(lead)
        assert lead.diagnostic_question == "מהו האתגר המרכזי בעסק שלך?"
        assert lead.diagnostic_sent_at is not None


@pytest.mark.asyncio
async def test_pre_call_brief_endpoint_and_generation(client, db_session, lifecycle_setup):
    user, lead = lifecycle_setup
    lead.diagnostic_question = "מה המטרה?"
    lead.diagnostic_answer = "הגדלת מכירות"
    db_session.commit()

    with patch(
        "src.modules.active_closing.lead_warming_service.ai_engine.analyze_interaction",
        new=AsyncMock(
            return_value={
                "core_pain": "רוצה להגדיל מכירות",
                "diagnostic_insight": "מחפש ליווי שיווקי",
                "opening_sentence": "היי, ראיתי שאתה מעוניין להגדיל מכירות.",
            }
        ),
    ):
        brief = await generate_pre_call_brief(db_session, str(user.id), str(lead.id))
        assert brief["core_pain"] == "רוצה להגדיל מכירות"
        assert brief["diagnostic_insight"] == "מחפש ליווי שיווקי"

    from src.core.security.dependencies import get_current_user

    app.dependency_overrides[get_current_user] = lambda: user
    try:
        response = client.get(f"/api/v1/leads/{lead.id}/pre-call-brief")
        assert response.status_code == 200
        data = response.json()
        assert data["lead_id"] == str(lead.id)
        assert "opening_sentence" in data
    finally:
        app.dependency_overrides.clear()


def test_slot_calculation_and_matching():
    slots = calculate_two_concrete_slots()
    assert len(slots) == 2
    assert "date" in slots[0]
    assert "time" in slots[0]

    matched = match_booking_slot_reply("1", slots)
    assert matched == slots[0]

    matched2 = match_booking_slot_reply("מחר", slots)
    assert matched2 == slots[0]


@pytest.mark.asyncio
async def test_post_call_value_drop_task(db_session, lifecycle_setup):
    user, lead = lifecycle_setup
    analysis = CallAnalysis(
        user_id=user.id,
        lead_id=lead.id,
        call_sid="CA_val_test_999",
        from_number=lead.phone_number,
        to_number="+972509998877",
        transcript="שיחת מכירה ללא סגירה, הלקוח התלבט לגבי המחיר.",
        call_summary="התלבטות מחיר",
        outcome="OBJECTION",
        primary_pain_point="חוסר זמן להטמעה",
        requires_human_approval=False,
        confidence_score=0.90,
    )
    db_session.add(analysis)
    db_session.commit()
    db_session.refresh(analysis)

    with (
        patch(
            "src.core.ai.rag.retriever.retrieve_relevant_chunks",
            new=AsyncMock(return_value=[MagicMock(content="החזר השקעה מהיר.")]),
        ),
        patch(
            "src.modules.integrations.adapters.whatsapp.whatsapp_adapter.send_template_message",
            return_value=True,
        ),
    ):
        res = send_post_call_value_drop(str(user.id), str(analysis.id))
        assert res == "Success"

        db_session.refresh(analysis)
        assert analysis.value_drop_sent_at is not None


@pytest.mark.asyncio
async def test_personalized_appointment_reminders_beat(db_session, lifecycle_setup):
    user, lead = lifecycle_setup
    scheduled_time = datetime.now(UTC) + timedelta(hours=24)
    appt = Appointment(
        user_id=user.id,
        lead_id=lead.id,
        scheduled_at=scheduled_time,
        status="CONFIRMED",
        service_name="פגישת ייעוץ",
    )
    db_session.add(appt)
    db_session.commit()
    db_session.refresh(appt)

    lead.diagnostic_question = "מה התקציב?"
    lead.diagnostic_answer = "5000 שח"
    db_session.commit()

    with patch(
        "src.modules.integrations.adapters.whatsapp.whatsapp_adapter.send_template_message",
        return_value=True,
    ):
        res = send_personalized_appointment_reminders()
        assert "Successfully sent 1" in res

        db_session.refresh(appt)
        assert appt.reminder_sent_at is not None
