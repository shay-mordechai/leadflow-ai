from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.core.database.models import (
    Base,
    BusinessProfile,
    InternalNote,
    Lead,
    Message,
    TeamMember,
    User,
)
from src.modules.active_closing import followup_tasks
from src.modules.fast_response import leads_router


@pytest.fixture
def db_session(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    if engine.dialect.name == "sqlite":
        Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    session = session_factory()
    monkeypatch.setattr(followup_tasks, "SessionLocal", session_factory)
    yield session
    session.close()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


class InMemoryRedis:
    def __init__(self):
        self.values = {}

    def incr(self, key):
        self.values[key] = int(self.values.get(key, 0)) + 1
        return self.values[key]

    def set(self, key, value, *, nx, ex):
        assert nx is True
        assert ex > 0
        if key in self.values:
            return None
        self.values[key] = value
        return True

    def close(self):
        return None


def test_round_robin_is_fair_and_tenant_scoped(db_session, monkeypatch):
    tenant_a = User(
        email="round-robin-a@example.com",
        name="Tenant A",
        hashed_password="unused",
    )
    tenant_b = User(
        email="round-robin-b@example.com",
        name="Tenant B",
        hashed_password="unused",
    )
    db_session.add_all([tenant_a, tenant_b])
    db_session.flush()
    agents_a = [
        TeamMember(tenant_id=tenant_a.id, display_name="Agent A"),
        TeamMember(tenant_id=tenant_a.id, display_name="Agent B"),
        TeamMember(tenant_id=tenant_a.id, display_name="Inactive", is_active=False),
    ]
    agent_b = TeamMember(tenant_id=tenant_b.id, display_name="Other Tenant Agent")
    db_session.add_all([*agents_a, agent_b])
    db_session.commit()

    client = InMemoryRedis()
    monkeypatch.setattr(leads_router.redis, "from_url", lambda *args, **kwargs: client)

    assignments = [
        leads_router._assign_round_robin_agent_id(db_session, tenant_a.id) for _ in range(4)
    ]

    expected = sorted((agents_a[0].id, agents_a[1].id), key=str)
    assert assignments == [expected[0], expected[1], expected[0], expected[1]]
    assert agent_b.id not in assignments
    assert client.values[f"team-inbox:{tenant_a.id}:round-robin"] == 4


def test_sla_breach_alert_is_deduplicated_and_redacted(db_session, monkeypatch):
    tenant = User(
        email="sla-manager@example.com",
        name="Manager PII",
        hashed_password="unused",
        personal_whatsapp="+972501234567",
    )
    db_session.add(tenant)
    db_session.flush()
    db_session.add(BusinessProfile(user_id=tenant.id, sla_target_minutes=15))
    stale_at = datetime.now(UTC) - timedelta(hours=1)
    lead = Lead(
        user_id=tenant.id,
        name="Lead PII",
        phone_number="+972509876543",
        email="lead-pii@example.com",
        requires_human=True,
        created_at=stale_at,
    )
    db_session.add(lead)
    db_session.flush()
    db_session.add(
        Message(
            lead_id=lead.id,
            sender_type="user",
            content="Private inbound message",
            created_at=stale_at,
        )
    )
    db_session.commit()

    client = InMemoryRedis()
    monkeypatch.setattr(followup_tasks.redis, "from_url", lambda *args, **kwargs: client)
    sender = Mock(return_value=True)
    monkeypatch.setattr(followup_tasks.whatsapp_adapter, "send_message", sender)

    first_result = followup_tasks.check_sla_breaches.run()
    second_result = followup_tasks.check_sla_breaches.run()

    assert first_result == "Sent 1 team inbox SLA alerts."
    assert second_result == "Sent 0 team inbox SLA alerts."
    sender.assert_called_once()
    alert_text = sender.call_args.kwargs["text"]
    assert "Manager PII" not in alert_text
    assert "Lead PII" not in alert_text
    assert "+972509876543" not in alert_text
    assert "lead-pii@example.com" not in alert_text


def test_internal_notes_are_tenant_owned(db_session):
    tenant_a = User(
        email="notes-a@example.com",
        name="Tenant A",
        hashed_password="unused",
    )
    tenant_b = User(
        email="notes-b@example.com",
        name="Tenant B",
        hashed_password="unused",
    )
    db_session.add_all([tenant_a, tenant_b])
    db_session.flush()
    lead = Lead(user_id=tenant_a.id, name="Private note lead")
    db_session.add(lead)
    db_session.flush()
    note = InternalNote(tenant_id=tenant_a.id, lead_id=lead.id, content="Team-only note")
    db_session.add(note)
    db_session.commit()

    assert db_session.query(InternalNote).filter_by(tenant_id=tenant_a.id).count() == 1
    assert db_session.query(InternalNote).filter_by(tenant_id=tenant_b.id).count() == 0
