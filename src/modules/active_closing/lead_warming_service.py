# src/services/lead_warming_service.py
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from src.core.ai.engine import ai_engine
from src.core.ai.rag.retriever import retrieve_relevant_chunks
from src.core.config import settings
from src.core.database.models import BusinessProfile, Lead, User
from src.core.database.session import reset_current_tenant_context, set_current_tenant_context
from src.core.security.plan_entitlements import require_plan_entitlement
from src.modules.integrations.adapters.whatsapp import whatsapp_adapter

logger = logging.getLogger("LeadWarmingService")


def _apply_pg_tenant_context(db: Session, tenant_id: str) -> None:
    """Apply transaction-local PostgreSQL RLS tenant context when running on PostgreSQL."""
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT set_config('app.current_tenant_id', :tid, true)"),
            {"tid": str(tenant_id)},
        )


async def generate_micro_diagnosis_question_async(
    db: Session, tenant_id: str, lead_id: str
) -> tuple[str, str]:
    """
    Generate one sharp, domain-specific consultative diagnostic question (max 18 words)
    using business profile and RAG context.
    """
    tenant_token = set_current_tenant_context(tenant_id)
    try:
        _apply_pg_tenant_context(db, tenant_id)
        lead = db.get(Lead, lead_id)
        if not lead or str(lead.user_id) != tenant_id:
            raise ValueError("Lead not found or unauthorized")
        tenant = db.query(User).filter(User.id == tenant_id).first()
        if tenant is None:
            raise ValueError("Tenant not found")
        require_plan_entitlement(tenant_id, tenant.plan_tier, "lead_warming")

        profile = db.scalar(
            select(BusinessProfile).where(BusinessProfile.user_id == tenant_id).limit(1)
        )
        b_type = profile.business_type if profile and profile.business_type else "General"
        b_name = profile.business_name if profile and profile.business_name else "העסק"

        rag_context = ""
        try:
            chunks = await retrieve_relevant_chunks(
                db, tenant_id, query=f"{b_type} customer challenges", limit=3
            )
            rag_context = "\n".join([c.content for c in chunks]) if chunks else ""
        except Exception as exc:
            logger.warning(f"RAG retrieval for micro-diagnosis failed: {exc}")

        prompt = f"""
<system>
You are an expert consultative sales strategist for {b_name} ({b_type}).
Based on the business knowledge, generate ONE sharp, consultative, professional diagnostic question in Hebrew (maximum 18 words) to ask a new lead.
Never be salesy or aggressive. Focus on uncovering their primary operational or personal pain point.
Return ONLY JSON with key: "question".
</system>
<business_knowledge>
{rag_context}
</business_knowledge>
"""
        try:
            response_dict = await ai_engine.analyze_interaction(
                system_prompt=prompt,
                text_input=f"Generate diagnostic question for lead: {lead.name or 'לקוח'}",
                sender_name=lead.name or "Lead",
            )
        except Exception:
            response_dict = {}

        question = (
            response_dict.get("question")
            or response_dict.get("reply_text")
            or "מהו האתגר המרכזי שתרצה שנפתור יחד?"
        )
        if len(question.split()) > 22:
            question = "מהו האתגר המרכזי שתרצה שנפתור יחד?"

        return question, b_name
    finally:
        reset_current_tenant_context(tenant_token)


async def trigger_pre_call_micro_diagnosis(tenant_id: str, lead_id: str) -> bool:
    """
    Celery task wrapper to generate and send pre-call micro-diagnosis question to new lead.
    """
    from src.core.database.session import SessionLocal

    db = SessionLocal()
    tenant_token = set_current_tenant_context(tenant_id)
    try:
        _apply_pg_tenant_context(db, tenant_id)
        lead = db.get(Lead, lead_id)
        if not lead or lead.diagnostic_sent_at is not None or not lead.phone_number:
            return False

        question, b_name = await generate_micro_diagnosis_question_async(db, tenant_id, lead_id)

        lead_name = lead.name or "יקר/ה"
        template_name = getattr(settings, "WHATSAPP_DIAGNOSTIC_TEMPLATE", "pre_call_diagnosis_he")

        flow_id = getattr(settings, "WHATSAPP_QUALIFICATION_FLOW_ID", None)
        if flow_id:
            flow_template = getattr(settings, "WHATSAPP_QUALIFICATION_FLOW_TEMPLATE", template_name)
            success = whatsapp_adapter.send_whatsapp_flow(
                to_phone=lead.phone_number,
                body=f"היי {lead_name}, נתחיל באבחון קצר לקראת השיחה.",
                flow_id=flow_id,
                flow_token=str(lead.id),
                flow_cta="המשך",
                service_window_open=False,
                template_name=flow_template,
                language_code="he",
                body_params=[lead_name, question, b_name],
            )
        else:
            success = whatsapp_adapter.send_template_message(
                to_phone=lead.phone_number,
                template_name=template_name,
                language_code="he",
                body_params=[lead_name, question, b_name],
            )

        if success:
            lead.diagnostic_question = question
            lead.diagnostic_sent_at = datetime.now(UTC)
            db.commit()
            logger.info(f"✅ Pre-call micro-diagnosis sent to lead {lead.id}")
            return True
        logger.warning(
            "Pre-call micro-diagnosis was not sent because the approved WhatsApp message failed."
        )
        return False
    except Exception as exc:
        db.rollback()
        logger.error(f"🔥 Error triggering pre-call micro-diagnosis: {exc}")
        return False
    finally:
        reset_current_tenant_context(tenant_token)
        db.close()


async def generate_pre_call_brief(db: Session, tenant_id: str, lead_id: str) -> dict[str, Any]:
    """
    Synthesize lead's micro-diagnosis answer, prior messages, and RAG context into a 3-line brief:
    1. Core pain/context
    2. Key diagnostic insight
    3. Recommended opening sentence for the call.
    """
    tenant_token = set_current_tenant_context(tenant_id)
    try:
        _apply_pg_tenant_context(db, tenant_id)
        lead = db.get(Lead, lead_id)
        if not lead or str(lead.user_id) != tenant_id:
            raise ValueError("Lead not found or unauthorized")
        tenant = db.query(User).filter(User.id == tenant_id).first()
        if tenant is None:
            raise ValueError("Tenant not found")
        entitlement = require_plan_entitlement(tenant_id, tenant.plan_tier, "pre_call_brief")

        messages = lead.messages or []
        msg_history = "\n".join([f"{m.sender_type}: {m.content}" for m in messages[-10:]])

        db.scalar(select(BusinessProfile).where(BusinessProfile.user_id == tenant_id).limit(1))

        rag_context = ""
        try:
            chunks = await retrieve_relevant_chunks(
                db, tenant_id, query=lead.diagnostic_answer or lead.name or "lead", limit=3
            )
            rag_context = "\n".join([c.content for c in chunks]) if chunks else ""
        except Exception:
            pass

        prompt = f"""
<system>
You are an expert sales briefing AI. Synthesize the lead's diagnostic response, conversation history, and business knowledge into a concise 3-line brief for the business owner before their phone call.
Output ONLY a JSON dictionary with keys:
- core_pain (str): 1 sentence describing core pain/context.
- diagnostic_insight (str): 1 sentence providing key diagnostic insight.
- opening_sentence (str): Recommended opening sentence for the business owner on the call.
</system>
<lead_name>{lead.name}</lead_name>
<diagnostic_question>{lead.diagnostic_question}</diagnostic_question>
<diagnostic_answer>{lead.diagnostic_answer}</diagnostic_answer>
<conversation_history>
{msg_history}
</conversation_history>
<knowledge>
{rag_context}
</knowledge>
"""
        try:
            res_dict = await ai_engine.analyze_interaction(
                system_prompt=prompt,
                text_input=f"Generate pre-call brief for {lead.name}",
                sender_name=lead.name or "Lead",
            )
        except Exception as exc:
            logger.warning(
                f"LLM pre-call brief generation failed; using deterministic fallback: {exc}"
            )
            res_dict = {}

        brief = {
            "lead_id": str(lead.id),
            "lead_name": lead.name,
            "core_pain": res_dict.get("core_pain")
            or lead.diagnostic_answer
            or "לא צוין כאב מרכזי.",
            "diagnostic_insight": res_dict.get("diagnostic_insight")
            or "ליד ממוקד שמעוניין בפתרון מהיר.",
            "opening_sentence": res_dict.get("opening_sentence")
            or f"היי {lead.name}, ראיתי שהתעניינת בשירות שלנו, בוא נבין יחד מה בדיוק חשוב לך.",
        }
        if entitlement.remaining_premium_tastes is not None:
            brief["remaining_premium_tastes"] = entitlement.remaining_premium_tastes
        return brief
    finally:
        reset_current_tenant_context(tenant_token)


def calculate_two_concrete_slots() -> list[dict[str, str]]:
    """Calculate 2 concrete future time slots (tomorrow and day after at business hours)."""
    now = datetime.now()
    slot1_date = now + timedelta(days=1)
    slot2_date = now + timedelta(days=2)
    return [
        {"date": slot1_date.strftime("%Y-%m-%d"), "time": "10:00", "label": "מחר בשעה 10:00"},
        {"date": slot2_date.strftime("%Y-%m-%d"), "time": "14:00", "label": "מחרתיים בשעה 14:00"},
    ]


def match_booking_slot_reply(
    reply_text: str, proposed_slots: list[dict[str, str]]
) -> dict[str, str] | None:
    """
    Match short user replies (e.g. '1', '2', 'מחר', '10:00', 'חמישי') to proposed slots.
    """
    text_lower = (reply_text or "").strip().lower()
    if text_lower in {"booking_slot_0", "slot_0"}:
        return proposed_slots[0] if len(proposed_slots) > 0 else None
    if text_lower in {"booking_slot_1", "slot_1"}:
        return proposed_slots[1] if len(proposed_slots) > 1 else None
    if text_lower in {"1", "ראשון", "הראשון", "10:00", "מחר"}:
        return proposed_slots[0] if len(proposed_slots) > 0 else None
    if text_lower in {"2", "שני", "השני", "14:00", "מחרתיים"}:
        return proposed_slots[1] if len(proposed_slots) > 1 else None

    for slot in proposed_slots:
        if slot["time"] in text_lower or slot["date"] in text_lower:
            return slot
    return None


def build_booking_quick_replies() -> list[dict[str, str]]:
    """Return stable quick-reply IDs for the two proposed slots and an alternative."""
    return [
        {"id": "booking_slot_0", "title": "Slot 1"},
        {"id": "booking_slot_1", "title": "Slot 2"},
        {"id": "booking_slot_other", "title": "Other Time"},
    ]
