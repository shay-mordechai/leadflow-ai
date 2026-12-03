---
name: whatsapp-pipeline-change
description: Enforce coordinated test updates, transaction safety, and FORCE RLS tenant isolation whenever modifying src/modules/fast_response/whatsapp_pipeline.py. Use before and after any edit to the WhatsApp fast-response pipeline.
---

1. **Co-Updated Regression Tests (`tests/test_whatsapp_pipeline.py`):**
   - Every behavioral, routing, interactive, or attribution edit to `src/modules/fast_response/whatsapp_pipeline.py` MUST include matching unit/regression coverage in `tests/test_whatsapp_pipeline.py` (or the dedicated feature suite alongside it).
   - Verify SQLite `:memory:` fixture compatibility (`Base.metadata.create_all(bind=engine)`) for any new DB state touched by the pipeline.
2. **Tenant Isolation (`FORCE RLS`) & Transaction Boundaries:**
   - Ensure tenant resolution and all DB reads/writes run under explicit tenant scoping (`SET LOCAL app.current_tenant_id` / `set_current_tenant_context` with `reset_current_tenant_context` in `try...finally`) and never introduce fail-open `IS NULL` policy bypasses.
   - Commit or release database sessions before awaiting external network or Gemini LLM calls (`7000ms` timeout) so connection pool slots are never held across I/O.
3. **Core Pipeline Security & Reliability Invariants:**
   - Preserve strict E.164 normalization before Redis `SET NX` idempotency and burst debouncing (`px=3500`).
   - Preserve `bleach` sanitization and XML boundary tags around untrusted user/Flow payloads, atomic AI credit reservation/release (`HTTP 402` on exhaustion), the `15`-turn automated handoff cap, and `mask_phone` / `mask_body` PII redaction in logs.
4. **Merge & Scope Hygiene:**
   - Inspect `git diff src/modules/fast_response/whatsapp_pipeline.py` before committing to ensure no concurrent feature hooks (echo filtering, interactive/Flow replies, booking confirmation, or CAPI dispatch) were accidentally dropped.
