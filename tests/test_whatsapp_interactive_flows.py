import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.database.models import Appointment, LeadStatus
from src.modules.active_closing.lead_warming_service import (
    build_booking_quick_replies,
    match_booking_slot_reply,
)
from src.modules.fast_response.whatsapp_pipeline import (
    _apply_flow_answers,
    _extract_interactive_data,
    _prepare_message_context,
)
from src.modules.integrations.adapters.whatsapp import WhatsAppAdapter


def _mock_graph_response():
    response = MagicMock(status_code=200, content=b'{"messages":[{"id":"wamid.test"}]}')
    response.json.return_value = {"messages": [{"id": "wamid.test"}]}
    return response


def test_interactive_button_payload_serialization():
    adapter = WhatsAppAdapter()
    with patch(
        "src.modules.integrations.adapters.whatsapp.requests.post",
        return_value=_mock_graph_response(),
    ) as mock_post:
        success = adapter.send_interactive_buttons(
            to_phone="+972501112233",
            body="Choose a time",
            buttons=build_booking_quick_replies(),
            service_window_open=True,
            phone_number_id="123456",
            access_token="test-token",
        )

    assert success is True
    payload = mock_post.call_args.kwargs["json"]
    assert payload["type"] == "interactive"
    assert payload["interactive"]["type"] == "button"
    assert payload["interactive"]["action"]["buttons"] == [
        {"type": "reply", "reply": {"id": "booking_slot_0", "title": "Slot 1"}},
        {"type": "reply", "reply": {"id": "booking_slot_1", "title": "Slot 2"}},
        {"type": "reply", "reply": {"id": "booking_slot_other", "title": "Other Time"}},
    ]


def test_interactive_list_and_flow_payload_serialization():
    adapter = WhatsAppAdapter()
    sections = [
        {
            "title": "Appointments",
            "rows": [{"id": "morning", "title": "Morning", "description": "10:00"}],
        }
    ]
    with patch(
        "src.modules.integrations.adapters.whatsapp.requests.post",
        return_value=_mock_graph_response(),
    ) as mock_post:
        assert adapter.send_interactive_list(
            to_phone="+972501112233",
            body="Choose a slot",
            button_title="View slots",
            sections=sections,
            service_window_open=True,
            phone_number_id="123456",
            access_token="test-token",
        )
        list_payload = mock_post.call_args.kwargs["json"]
        assert list_payload["interactive"]["type"] == "list"
        assert list_payload["interactive"]["action"]["sections"] == sections

        assert adapter.send_whatsapp_flow(
            to_phone="+972501112233",
            body="Qualification",
            flow_id="flow-123",
            flow_token="lead-123",
            service_window_open=True,
            phone_number_id="123456",
            access_token="test-token",
        )
        flow_payload = mock_post.call_args.kwargs["json"]

    assert flow_payload["interactive"]["type"] == "flow"
    assert flow_payload["interactive"]["action"]["parameters"]["flow_id"] == "flow-123"
    assert flow_payload["interactive"]["action"]["parameters"]["flow_action_payload"] == {
        "screen": "WELCOME",
        "data": {},
    }


def test_interactive_message_uses_template_outside_service_window():
    adapter = WhatsAppAdapter()
    with patch.object(adapter, "send_template_message", return_value=True) as mock_template:
        success = adapter.send_interactive_buttons(
            to_phone="+972501112233",
            body="Choose a time",
            buttons=build_booking_quick_replies(),
            service_window_open=False,
            template_name="booking_slots",
        )

    assert success is True
    components = mock_template.call_args.kwargs["template_components"]
    assert [component["sub_type"] for component in components] == ["quick_reply"] * 3
    assert components[1]["parameters"] == [{"type": "payload", "payload": "booking_slot_1"}]


def test_nfm_reply_answers_are_sanitized_and_mapped_to_lead():
    message = {
        "type": "interactive",
        "interactive": {
            "nfm_reply": {
                "response_json": json.dumps(
                    {
                        "flow_token": "internal-token",
                        "answers": {
                            "full_name": "<script>alert(1)</script>Ada",
                            "city": "<img src=x onerror=alert(2)>Tel Aviv",
                            "qualification_score": "92",
                            "booking_slot": "booking_slot_1",
                        },
                    }
                )
            }
        },
    }

    text_body, slot_id, answers = _extract_interactive_data(message)
    lead = SimpleNamespace(
        extracted_state=None,
        name=None,
        email=None,
        city=None,
        diagnostic_answer=None,
        qualification_score=None,
    )
    _apply_flow_answers(lead, answers)

    assert slot_id == "booking_slot_1"
    assert "<" not in text_body
    assert lead.name == "alert(1)Ada"
    assert lead.city == "Tel Aviv"
    assert lead.qualification_score == 92
    assert lead.extracted_state["flow_answers"] == answers


@pytest.mark.asyncio
async def test_quick_reply_button_books_appointment_in_one_turn():
    slots = [
        {"date": "2026-12-05", "time": "10:00", "label": "Tomorrow at 10:00"},
        {"date": "2026-12-06", "time": "14:00", "label": "Day after at 14:00"},
    ]
    user = SimpleNamespace(id="user-id")
    lead = SimpleNamespace(
        id="lead-id",
        status=LeadStatus.IN_PROGRESS,
        diagnostic_question=None,
        diagnostic_answer=None,
        extracted_state={"proposed_slots": slots},
        needs_followup=True,
    )
    agent = SimpleNamespace(is_active=True)
    db = MagicMock()
    db.scalar = AsyncMock(side_effect=[None, agent, lead])
    db.flush = AsyncMock()

    with (
        patch(
            "src.modules.fast_response.whatsapp_pipeline._resolve_tenant",
            new=AsyncMock(return_value=(user, None)),
        ),
        patch(
            "src.modules.fast_response.whatsapp_pipeline.send_whatsapp_message",
            new=AsyncMock(return_value="wamid.confirm"),
        ) as mock_send,
    ):
        result, _ = await _prepare_message_context(
            db=db,
            metadata={"phone_number_id": "123456"},
            contacts=[],
            message={
                "id": "wamid.slot",
                "from": "972501112233",
                "type": "interactive",
                "interactive": {
                    "type": "button_reply",
                    "button_reply": {"id": "booking_slot_1", "title": "Slot 2"},
                },
            },
        )

    appointments = [
        call.args[0] for call in db.add.call_args_list if isinstance(call.args[0], Appointment)
    ]
    assert result == "slot_confirmed"
    assert len(appointments) == 1
    assert appointments[0].scheduled_at.isoformat() == "2026-12-06T14:00:00+00:00"
    assert lead.extracted_state == {}
    assert lead.needs_followup is False
    mock_send.assert_awaited_once()
    assert match_booking_slot_reply("booking_slot_1", slots) == slots[1]
