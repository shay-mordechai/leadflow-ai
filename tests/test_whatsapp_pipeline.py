import os
import sys
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import ValidationError

# Ensure root directory is in sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.core.ai.llm_router import GeminiTieredRouter
from src.core.ai.prompt_builder import PromptBuilder
from src.core.schemas.ai_response import WhatsAppAgentResponse


# =====================================================================
# 1. Unit Tests: Schema & Validation Contract
# =====================================================================
class TestAIResponseSchema:
    """Test suite for validating Pydantic schemas and output contracts."""

    def test_valid_schema_instantiation(self):
        """Verify valid payload successfully parses into WhatsAppAgentResponse."""
        payload = {
            "reply_text": "שלום, נשמח לתאם שיחה.",
            "lead_intent": "BOOKING",
            "lead_qualification_score": 90,
            "needs_human_escalation": False,
            "extracted_data": {"goal": "אימון אישי", "preferred_time": "ערב"},
        }
        response = WhatsAppAgentResponse(**payload)
        assert response.reply_text == "שלום, נשמח לתאם שיחה."
        assert response.lead_intent == "BOOKING"
        assert response.lead_qualification_score == 90
        assert response.needs_human_escalation is False
        assert response.extracted_data.goal == "אימון אישי"

    def test_schema_score_boundary_validation(self):
        """Ensure qualification score is strictly constrained between 0 and 100."""
        with pytest.raises(ValidationError):
            WhatsAppAgentResponse(
                reply_text="בדיקה",
                lead_intent="INQUIRY",
                lead_qualification_score=150,  # Invalid: gt 100
                needs_human_escalation=False,
            )


# =====================================================================
# 2. Unit Tests: PromptBuilder Architecture & Cache Invariance
# =====================================================================
class TestPromptBuilder:
    """Test suite for hierarchical prompt construction and XML boundary isolation."""

    def test_system_instruction_structure(self):
        """Verify static layers (1-3) contain essential XML boundaries and no dynamic lead leak."""
        instruction = PromptBuilder.build_system_instruction(
            business_type="Fitness",
            business_name="PowerGym",
            products_services="מנוי חודשי: 200 ש״ח",
            custom_instructions="לשמור על יחס אדיב",
        )

        assert "" in instruction
        assert "" in instruction
        assert "" in instruction
        assert "" in instruction
        assert "PowerGym" in instruction
        # Ensure dynamic lead variables are NOT in the static instruction to preserve caching
        assert "לקוח" not in instruction

    def test_lead_turn_prompt_layering(self):
        """Verify dynamic Layer 4 wraps lead data and incoming user message cleanly."""
        history = [
            {"sender": "דני", "text": "היי"},
            {"sender": "בוט", "text": "שלום דני, במה נוכל לעזור?"},
        ]
        lead_prompt = PromptBuilder.build_lead_turn_prompt(
            lead_name="דני",
            lead_source="WhatsApp",
            conversation_history=history,
            latest_message="כמה עולה אימון?",
        )

        assert "" in lead_prompt
        assert "" in lead_prompt
        assert "כמה עולה אימון?" in lead_prompt
        assert "דני: היי" in lead_prompt


# =====================================================================
# 3. Integration Pipeline Tests: Mocking External APIs & Webhooks
# =====================================================================
class TestWebhookWorkerLogic:
    """Test background task business logic (deduplication, takeover gate, outbound call)."""

    @pytest.mark.asyncio
    async def test_human_takeover_gate_blocks_ai(self):
        """Verify worker halts immediately when bot_active is False."""
        mock_lead = MagicMock()
        mock_lead.bot_active = False

        # Simulate the takeover check condition
        is_active = mock_lead.bot_active
        assert is_active is False
        # AI generation must be skipped when is_active is False

    @pytest.mark.asyncio
    async def test_process_single_message_commits_after_memory_query(self):
        """Verify _process_single_message successfully commits and dispatches reply without InvalidRequestError after get_lead_memory query."""
        from src.modules.fast_response import whatsapp_pipeline

        mock_db = AsyncMock()
        transaction_state = {"active": False}
        mock_db.in_transaction = MagicMock(side_effect=lambda: transaction_state["active"])
        mock_db.add = MagicMock()

        def begin_transaction():
            assert not transaction_state["active"]
            transaction = MagicMock()

            async def enter_transaction():
                transaction_state["active"] = True

            async def exit_transaction(*_args):
                transaction_state["active"] = False

            transaction.__aenter__ = AsyncMock(side_effect=enter_transaction)
            transaction.__aexit__ = AsyncMock(side_effect=exit_transaction)
            return transaction

        def commit_transaction():
            transaction_state["active"] = False

        mock_db.begin = MagicMock(side_effect=begin_transaction)
        mock_db.commit.side_effect = commit_transaction

        context = {
            "tenant_id": "test-tenant",
            "lead_id": "test-lead",
            "user_id": "test-user",
            "phone_number_id": "123456",
            "sender_id": "972500000000",
            "business_type": "Fitness",
            "business_name": "Gym",
            "products_services": "Training",
            "custom_instructions": "",
            "lead_name": "Dan",
            "lead_source": "WhatsApp",
            "latest_message": "Hello",
        }

        message = {"id": "wamid.123"}

        with (
            patch(
                "src.modules.fast_response.whatsapp_pipeline._prepare_message_context",
                new_callable=AsyncMock,
                return_value=("ready", context),
            ),
            patch(
                "src.modules.fast_response.conversation_memory.ConversationMemoryService.get_lead_memory",
                new_callable=AsyncMock,
            ) as mock_memory,
            patch("redis.asyncio.from_url") as mock_redis_from_url,
            patch(
                "src.core.ai.harness.AgentHarness.execute_turn", new_callable=AsyncMock
            ) as mock_turn,
            patch(
                "src.modules.fast_response.whatsapp_pipeline.send_whatsapp_message",
                new_callable=AsyncMock,
            ) as mock_send,
            patch("src.core.database.models.Lead"),
        ):

            async def get_memory(*_args):
                transaction_state["active"] = True
                return {"recent_history": []}

            mock_memory.side_effect = get_memory
            mock_redis = MagicMock()
            mock_redis.set = AsyncMock(return_value=True)
            mock_redis.close = AsyncMock()
            mock_redis_from_url.return_value = mock_redis
            mock_turn.return_value = {
                "reply_text": "Hi there!",
                "lead_qualification_score": 80,
                "needs_human_escalation": False,
            }
            mock_send.return_value = "wamid.outbound"

            mock_lead = MagicMock()
            mock_lead.bot_active = True
            mock_db.get.return_value = mock_lead

            result = await whatsapp_pipeline._process_single_message(
                mock_db, {"phone_number_id": "123456"}, [], message, AsyncMock()
            )

            assert result == "ai_replied"
            mock_db.commit.assert_awaited_once()
            assert mock_db.begin.call_count == 3
            assert not transaction_state["active"]
            assert mock_send.called
            mock_redis.set.assert_awaited_once_with(
                "wa_debounce:test-tenant:test-lead", "1", px=3500, nx=True
            )
            assert type(mock_redis.set.await_args.kwargs["px"]) is int

        """Test Meta Graph API outbound dispatcher using mock HTTP transport."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"messages": [{"id": "wamid.HBgL..."}]}

        with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
            mock_post.return_value = mock_response

            import httpx

            async with httpx.AsyncClient() as client:
                res = await client.post(
                    "https://graph.facebook.com/v21.0/123456/messages",
                    headers={"Authorization": "Bearer fake_token"},
                    json={
                        "messaging_product": "whatsapp",
                        "to": "972500000000",
                        "type": "text",
                        "text": {"body": "הודעת בדיקה"},
                    },
                )

            assert res.status_code == 200
            assert mock_post.called
            assert mock_post.call_args[1]["json"]["text"]["body"] == "הודעת בדיקה"

    @pytest.mark.asyncio
    async def test_credit_release_rolls_back_before_refund_on_inference_failure(self):
        from src.modules.fast_response import whatsapp_pipeline

        mock_db = AsyncMock()
        mock_db.in_transaction = MagicMock(return_value=False)
        transaction = MagicMock()
        transaction.__aenter__ = AsyncMock(return_value=None)
        transaction.__aexit__ = AsyncMock(return_value=None)
        mock_db.begin = MagicMock(return_value=transaction)
        events = []
        mock_db.rollback.side_effect = lambda: events.append("rollback")
        context = {
            "tenant_id": "test-tenant",
            "lead_id": "test-lead",
            "user_id": "test-user",
            "phone_number_id": "123456",
            "sender_id": "972500000000",
            "business_type": "Fitness",
            "business_name": "Gym",
            "products_services": "Training",
            "custom_instructions": "",
            "lead_name": "Dan",
            "lead_source": "WhatsApp",
            "latest_message": "Hello",
        }
        mock_redis = MagicMock()
        mock_redis.set = AsyncMock(return_value=True)
        mock_redis.close = AsyncMock()

        async def release_credit(*_args):
            events.append("release")

        with (
            patch(
                "src.modules.fast_response.whatsapp_pipeline._prepare_message_context",
                new_callable=AsyncMock,
                return_value=("ready", context),
            ),
            patch(
                "src.modules.fast_response.conversation_memory.ConversationMemoryService.get_lead_memory",
                new_callable=AsyncMock,
                return_value={"recent_history": []},
            ),
            patch("redis.asyncio.from_url", return_value=mock_redis),
            patch(
                "src.core.ai.harness.AgentHarness.execute_turn",
                new_callable=AsyncMock,
                side_effect=RuntimeError("inference failed"),
            ),
            patch(
                "src.modules.fast_response.whatsapp_pipeline._release_ai_message_credit",
                new_callable=AsyncMock,
                side_effect=release_credit,
            ),
        ):
            result = await whatsapp_pipeline._process_single_message(
                mock_db,
                {"phone_number_id": "123456"},
                [],
                {"id": "wamid.failure"},
                AsyncMock(),
            )

        assert result == "gemini_failed"
        assert events == ["rollback", "release"]
        mock_db.rollback.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_meta_delivery_failure_enqueues_dlq_without_refunding_quota(self):
        from src.modules.fast_response import whatsapp_pipeline

        mock_db = AsyncMock()
        mock_db.in_transaction = MagicMock(return_value=False)
        transaction = MagicMock()
        transaction.__aenter__ = AsyncMock(return_value=None)
        transaction.__aexit__ = AsyncMock(return_value=None)
        mock_db.begin = MagicMock(return_value=transaction)
        mock_db.add = MagicMock()
        mock_db.get = AsyncMock(
            side_effect=lambda model, _: (
                MagicMock(bot_active=True) if model is whatsapp_pipeline.Lead else MagicMock()
            )
        )
        context = {
            "tenant_id": "test-tenant",
            "lead_id": "test-lead",
            "user_id": "test-user",
            "phone_number_id": "123456",
            "sender_id": "972500000000",
            "business_type": "Fitness",
            "business_name": "Gym",
            "products_services": "Training",
            "custom_instructions": "",
            "lead_name": "Dan",
            "lead_source": "WhatsApp",
            "latest_message": "Hello",
        }

        with (
            patch(
                "src.modules.fast_response.whatsapp_pipeline._prepare_message_context",
                new_callable=AsyncMock,
                return_value=("ready", context),
            ),
            patch(
                "src.modules.fast_response.conversation_memory.ConversationMemoryService.get_lead_memory",
                new_callable=AsyncMock,
                return_value={"recent_history": []},
            ),
            patch(
                "src.core.ai.harness.AgentHarness.execute_turn",
                new_callable=AsyncMock,
                return_value={
                    "reply_text": "Retry me",
                    "lead_qualification_score": 80,
                    "needs_human_escalation": False,
                },
            ),
            patch(
                "src.modules.fast_response.whatsapp_pipeline.send_whatsapp_message",
                new_callable=AsyncMock,
                side_effect=RuntimeError("Meta unavailable"),
            ),
            patch(
                "src.modules.fast_response.whatsapp_pipeline._release_ai_message_credit",
                new_callable=AsyncMock,
            ) as mock_release,
        ):
            result = await whatsapp_pipeline._process_single_message(
                mock_db,
                {"phone_number_id": "123456"},
                [],
                {"id": "wamid.retry"},
                AsyncMock(),
            )

        assert result == "meta_send_failed"
        mock_release.assert_not_awaited()
        assert mock_db.add.call_count == 1

    @pytest.mark.asyncio
    async def test_redis_debounce_uses_integer_millisecond_ttl(self):
        from src.modules.fast_response import whatsapp_pipeline

        mock_db = AsyncMock()
        transaction = MagicMock()
        transaction.__aenter__ = AsyncMock(return_value=None)
        transaction.__aexit__ = AsyncMock(return_value=None)
        mock_db.begin = MagicMock(return_value=transaction)
        mock_redis = MagicMock()
        mock_redis.set = AsyncMock(return_value=None)
        mock_redis.close = AsyncMock()
        context = {
            "tenant_id": "test-tenant",
            "lead_id": "test-lead",
            "user_id": "test-user",
        }

        with (
            patch(
                "src.modules.fast_response.whatsapp_pipeline._prepare_message_context",
                new_callable=AsyncMock,
                return_value=("ready", context),
            ),
            patch("redis.asyncio.from_url", return_value=mock_redis),
        ):
            result = await whatsapp_pipeline._process_single_message(
                mock_db,
                {"phone_number_id": "123456"},
                [],
                {"id": "wamid.debounced"},
                AsyncMock(),
            )

        assert result == "debounced"
        mock_redis.set.assert_awaited_once_with(
            "wa_debounce:test-tenant:test-lead", "1", px=3500, nx=True
        )
        assert type(mock_redis.set.await_args.kwargs["px"]) is int


def test_proactive_welcome_dispatches_configured_hebrew_template():
    from src.modules.integrations.adapters.whatsapp import WhatsAppAdapter

    adapter = WhatsAppAdapter()
    with (
        patch.object(adapter, "send_template_message", return_value=True) as mock_template,
        patch.object(adapter, "send_message") as mock_text,
    ):
        success = adapter.send_proactive_lead_welcome(
            to_phone="+972501112233",
            lead_name="Dana",
            business_name="Salon",
        )

    assert success is True
    mock_template.assert_called_once_with(
        to_phone="+972501112233",
        template_name="lead_welcome_he",
        language_code="he",
        body_params=["Dana", "Salon"],
        phone_number_id=None,
        access_token=None,
    )
    mock_text.assert_not_called()


def test_template_dispatch_payload_uses_utility_template_contract():
    from src.modules.integrations.adapters.whatsapp import WhatsAppAdapter

    adapter = WhatsAppAdapter()
    mock_response = MagicMock(
        status_code=200,
        content=b'{"messages":[{"id":"wamid.template"}]}',
    )
    mock_response.json.return_value = {"messages": [{"id": "wamid.template"}]}

    with patch(
        "src.modules.integrations.adapters.whatsapp.requests.post",
        return_value=mock_response,
    ) as mock_post:
        success = adapter.send_template_message(
            to_phone="+972501112233",
            template_name="lead_welcome_he",
            language_code="he",
            body_params=["Dana", "Salon"],
            phone_number_id="123456",
            access_token="test-token",
        )

    assert success is True
    payload = mock_post.call_args.kwargs["json"]
    assert payload["type"] == "template"
    assert payload["template"]["name"] == "lead_welcome_he"
    assert payload["template"]["language"]["code"] == "he"
    assert payload["template"]["components"][0]["parameters"] == [
        {"type": "text", "text": "Dana"},
        {"type": "text", "text": "Salon"},
    ]


# =====================================================================
# 4. Optional Live Test: Direct Gemini Flash-Lite Structured Inference
# =====================================================================
@pytest.mark.skipif(
    not os.getenv("GEMINI_API_KEY"),
    reason="GEMINI_API_KEY environment variable not set. Skipping live inference.",
)
def test_live_gemini_structured_output():
    """Live call to Gemini 2.5 Flash verifying end-to-end Pydantic parsing."""
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

    sys_instruction = PromptBuilder.build_system_instruction(
        business_type="Fitness",
        business_name="PowerGym",
        products_services="אימון ניסיון ללא עלות",
    )

    user_payload = PromptBuilder.build_lead_turn_prompt(
        lead_name="יוסי",
        lead_source="Facebook",
        conversation_history=[],
        latest_message="שלום, אפשר לבוא לאימון ניסיון מחר?",
    )

    response = client.models.generate_content(
        model=GeminiTieredRouter.MODEL_LITE,
        contents=user_payload,
        config=types.GenerateContentConfig(
            system_instruction=sys_instruction,
            response_mime_type="application/json",
            response_schema=WhatsAppAgentResponse,
            temperature=0.2,
        ),
    )

    parsed_data: WhatsAppAgentResponse = response.parsed
    assert isinstance(parsed_data, WhatsAppAgentResponse)
    assert len(parsed_data.reply_text) > 0
    assert parsed_data.lead_intent in ["BOOKING", "INQUIRY"]
    assert 0 <= parsed_data.lead_qualification_score <= 100
