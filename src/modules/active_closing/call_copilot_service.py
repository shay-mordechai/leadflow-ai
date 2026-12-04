# src/services/call_copilot_service.py
import logging

from sqlalchemy import text
from sqlalchemy.orm import Session

from src.core.ai.engine import ai_engine
from src.core.ai.rag.retriever import retrieve_relevant_chunks
from src.core.config import settings
from src.core.database.models import CallAnalysis, Lead, LeadSource, PendingApproval, User
from src.core.database.session import reset_current_tenant_context, set_current_tenant_context
from src.core.security.plan_entitlements import require_plan_entitlement

logger = logging.getLogger("CallCopilotService")


class CallCopilotService:
    """Reusable service for telephony post-call analysis and real-time call copilot."""

    async def analyze_and_route_call(
        self,
        db: Session,
        tenant_id: str,
        call_sid: str,
        from_number: str,
        to_number: str,
        transcript: str,
    ) -> CallAnalysis:
        tenant_token = set_current_tenant_context(tenant_id)
        try:
            if db.bind is not None and db.bind.dialect.name == "postgresql":
                db.execute(
                    text("SELECT set_config('app.current_tenant_id', :tid, true)"),
                    {"tid": str(tenant_id)},
                )
            tenant = db.query(User).filter(User.id == tenant_id).first()
            if tenant is None:
                raise ValueError("Tenant not found")
            require_plan_entitlement(tenant_id, tenant.plan_tier, "call_analysis")
            return await self._analyze_and_route_call_in_tenant_context(
                db, tenant_id, call_sid, from_number, to_number, transcript
            )
        finally:
            reset_current_tenant_context(tenant_token)

    async def _analyze_and_route_call_in_tenant_context(
        self,
        db: Session,
        tenant_id: str,
        call_sid: str,
        from_number: str,
        to_number: str,
        transcript: str,
    ) -> CallAnalysis:
        """
        Analyze call transcript with RAG context, execute tiered LLM routing,
        persist CallAnalysis under RLS, and route action (HITL PendingApproval vs. Delayed WhatsApp).
        """
        logger.info(f"🧠 Running CallCopilot analysis for call_sid={call_sid}, tenant={tenant_id}")

        try:
            chunks = await retrieve_relevant_chunks(
                db=db, tenant_id=tenant_id, query=transcript, limit=5
            )
            knowledge_context = (
                "\n".join([c.content for c in chunks])
                if chunks
                else "No specific business knowledge uploaded."
            )
        except Exception as exc:
            logger.warning(f"RAG retrieval skipped or failed during call analysis: {exc}")
            knowledge_context = "Business knowledge unavailable."

        system_prompt = f"""
<system>
You are an expert AI Sales & Diagnostic Copilot for business phone calls.
Analyze the call transcript, consult the business knowledge context, and output a JSON dictionary containing:
- call_summary (str): 2-3 sentences summary.
- requires_human_approval (bool): true if pricing, discounts, legal terms, or commitments are mentioned.
- confidence_score (float): 0.0 to 1.0.
- should_send_whatsapp (bool): true if follow-up WhatsApp is appropriate.
- whatsapp_topic (str): topic for Meta template.
- whatsapp_answer (str): concise follow-up answer.
- diagnostic_followup_questions (list[str]): 1-2 sharp professional questions (max 15 words each).
- unresolved_question (str | None): any unresolved customer question.

Business Knowledge Context:
<retrieved_knowledge>
{knowledge_context}
</retrieved_knowledge>
</system>
"""

        try:
            analysis_dict = await ai_engine.analyze_interaction(
                system_prompt=system_prompt,
                text_input=f"<transcript>\n{transcript}\n</transcript>",
                sender_name=from_number,
            )
            summary = analysis_dict.get("call_summary") or analysis_dict.get(
                "reply_text", "שיחת לקוח טלפונית נותחה בהצלחה."
            )
            requires_human = analysis_dict.get("requires_human_approval", True)
            confidence = float(analysis_dict.get("confidence_score", 0.90))
            should_whatsapp = bool(analysis_dict.get("should_send_whatsapp", True))
            whatsapp_topic = analysis_dict.get("whatsapp_topic", "סיכום שיחה")
            whatsapp_answer = analysis_dict.get("whatsapp_answer", summary[:100])
            diagnostic_qs = analysis_dict.get(
                "diagnostic_followup_questions", ["מהו האתגר המרכזי שתרצה שנפתור יחד בפגישת ההמשך?"]
            )
            unresolved = analysis_dict.get("unresolved_question")
        except Exception as e:
            logger.error(f"LLM analysis execution failed: {e}")
            summary = "שיחת טלפון הסתיימה ונותחה."
            requires_human = True
            confidence = 0.5
            should_whatsapp = False
            whatsapp_topic = None
            whatsapp_answer = None
            diagnostic_qs = ["כיצד נוכל לסייע לך בהמשך?"]
            unresolved = None

        try:
            if db.bind is not None and db.bind.dialect.name == "postgresql":
                db.execute(
                    text("SELECT set_config('app.current_tenant_id', :tid, true)"),
                    {"tid": str(tenant_id)},
                )
            call_analysis = CallAnalysis(
                user_id=tenant_id,
                call_sid=call_sid,
                from_number=from_number,
                to_number=to_number,
                transcript=transcript,
                call_summary=summary,
                unresolved_question=unresolved,
                should_send_whatsapp=should_whatsapp,
                whatsapp_topic=whatsapp_topic,
                whatsapp_answer=whatsapp_answer,
                requires_human_approval=requires_human,
                confidence_score=confidence,
                diagnostic_followup_questions=diagnostic_qs,
                status="PROCESSED",
            )
            db.add(call_analysis)
            db.commit()
            db.refresh(call_analysis)

            lead = (
                db.query(Lead)
                .filter(Lead.user_id == tenant_id, Lead.phone_number.contains(from_number[-9:]))
                .first()
            )
            if not lead:
                lead = Lead(
                    user_id=tenant_id,
                    name=f"Caller {from_number[-4:]}",
                    phone_number=from_number,
                    source=LeadSource.MANUAL,
                    status="NEW",
                )
                db.add(lead)
                db.commit()
                db.refresh(lead)

            call_analysis.lead_id = lead.id
            call_analysis.outcome = analysis_dict.get("outcome", "INQUIRY")
            call_analysis.primary_pain_point = unresolved or summary[:150]
            db.commit()

            # Schedule 24h post-call RAG value drop if not booked
            if call_analysis.outcome != "BOOKED":
                try:
                    from src.modules.active_closing.followup_tasks import send_post_call_value_drop

                    delay_sec = getattr(settings, "VALUE_DROP_DELAY_SECONDS", 86400)
                    logger.info(
                        "⏳ Scheduling 24h post-call value drop task (countdown=%s) for call_analysis=%s",
                        delay_sec,
                        call_analysis.id,
                    )
                    send_post_call_value_drop.apply_async(
                        args=[tenant_id, str(call_analysis.id)],
                        countdown=delay_sec,
                    )
                except Exception as sched_err:
                    logger.warning(
                        "Failed to schedule post-call value drop task for call_analysis=%s: %s",
                        call_analysis.id,
                        sched_err,
                    )

            if requires_human or confidence < 0.85:
                logger.info(
                    f"🔒 Routing post-call follow-up to PendingApproval (HITL). Requires human: {requires_human}, Confidence: {confidence}"
                )
                approval = PendingApproval(
                    user_id=tenant_id,
                    lead_id=lead.id,
                    action_type="POST_CALL_WHATSAPP",
                    draft_reply=whatsapp_answer or summary,
                    action_payload={
                        "call_sid": call_sid,
                        "whatsapp_topic": whatsapp_topic,
                        "diagnostic_questions": diagnostic_qs,
                    },
                    status="PENDING",
                )
                db.add(approval)
                call_analysis.status = "PENDING_APPROVAL"
                db.commit()
            elif should_whatsapp:
                logger.info(
                    f"⏰ Scheduling delayed WhatsApp template dispatch (countdown=120) for call_sid={call_sid}"
                )
                call_analysis.status = "WHATSAPP_SCHEDULED"
                db.commit()
                from src.modules.active_closing.telephony_tasks import send_post_call_whatsapp

                send_post_call_whatsapp.apply_async(
                    args=[tenant_id, lead.phone_number, whatsapp_topic, whatsapp_answer],
                    countdown=120,
                )
            else:
                call_analysis.status = "SKIPPED_NO_WHATSAPP"
                db.commit()

            db.refresh(call_analysis)
            return call_analysis

        except Exception as exc:
            db.rollback()
            logger.error(f"🔥 Error persisting call analysis and routing: {exc}")
            raise


call_copilot_service = CallCopilotService()
