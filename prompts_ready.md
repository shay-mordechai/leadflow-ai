# 🤖 LeadFlow AI — Agent-Ready Execution Prompts (`prompts_ready.md`)

> **How to use:** Run prompts **one by one** in order (`P0` → `P1` → `P2` → `V2`) on a dedicated git branch (e.g., `feat/<short-name>`). Always confirm `./scripts/verify_harness.sh` passes before merging to `main`.
---

## 🚨 TIER 1: P0 Immediate Blockers

### Prompt 01 — [P0] WhatsApp Pipeline Transaction & Debounce Fix
**Target:** `src/modules/fast_response/whatsapp_pipeline.py`, `tests/test_whatsapp_pipeline.py`

```markdown
Fix the AsyncSession transaction lifecycle and Redis debounce type bug in `src/modules/fast_response/whatsapp_pipeline.py`:

1. **Transaction Boundary Fix:** Close/commit the implicit read transaction opened by `ConversationMemoryService.get_lead_memory()` before entering `async with db.begin():`. Ensure an explicit `await db.rollback()` runs before `_release_ai_message_credit()` on error paths so SQLAlchemy never raises an active-transaction error during credit refunds.
2. **Redis Debounce Milliseconds Fix:** Replace float `ex=3.5` with integer milliseconds `px=3500` in the Redis burst debounce call so strict Redis clients never reject float TTLs.
3. **Tests:** Add/update unit tests in `tests/test_whatsapp_pipeline.py` verifying (a) clean transaction entry after `get_lead_memory()`, (b) credit release rollback on failure, and (c) `px=3500` integer millisecond TTL.

Verify with:
ruff check src tests
pytest tests/test_whatsapp_pipeline.py -v
./scripts/verify_harness.sh
```
DONE!

---
### Global Guardrails
- Preserve Modular Monolith boundaries (`src/core/` vs. `src/modules/`).
- Enforce PostgreSQL `FORCE ROW LEVEL SECURITY` (`SET LOCAL app.current_tenant_id`) on every tenant table and query.
- Enforce SSRF protection (`follow_redirects=False`, host allowlists, no private/loopback IPs) and PII redaction in logs/alerts.
- Write all code comments in professional English.
- Run `ruff check`, `alembic check`, and `./scripts/verify_harness.sh` before finishing.

### Prompt 02 — [P0] Cold-Lead & Post-Call Meta Utility Template Dispatcher (`lead_welcome_he`)
**Target:** `src/modules/integrations/adapters/whatsapp.py`, `src/modules/fast_response/leads_router.py`, `src/modules/integrations/webhooks/facebook.py`, `src/modules/integrations/webhooks/marketing.py`, `src/modules/active_closing/telephony_tasks.py`

```markdown
Unify outbound cold-lead and post-call WhatsApp outreach behind Meta Utility Templates (`lead_welcome_he`) to comply with Meta's 24-hour service window:

1. **Unified Template Dispatcher (`src/modules/integrations/adapters/whatsapp.py`):** Ensure `send_template_message` and `send_proactive_lead_welcome` support approved Meta Utility Templates (default `lead_welcome_he`, language `he`) with safe fallback logging and zero PII in logs.
2. **Wire All Lead Ingestion Entrypoints:** Connect `send_proactive_lead_welcome` across:
   - `src/modules/fast_response/leads_router.py`
   - `src/modules/integrations/webhooks/facebook.py`
   - `src/modules/integrations/webhooks/marketing.py`
3. **Wire Post-Call Follow-Up (`src/modules/active_closing/telephony_tasks.py`):** Update `send_post_call_whatsapp` to check whether the lead is inside an active 24h WhatsApp window; if outside, dispatch the approved Utility Template instead of free-form text.
4. **Tests:** Update and run `tests/test_call_copilot.py`, `tests/security/test_lead_ingestion_security.py`, and `tests/test_whatsapp_pipeline.py` to confirm template dispatch works under PostgreSQL RLS.

Verify with:
ruff check src tests
./scripts/verify_harness.sh
```
DONE!
---
### Global Guardrails
- Preserve Modular Monolith boundaries (`src/core/` vs. `src/modules/`).
- Enforce PostgreSQL `FORCE ROW LEVEL SECURITY` (`SET LOCAL app.current_tenant_id`) on every tenant table and query.
- Enforce SSRF protection (`follow_redirects=False`, host allowlists, no private/loopback IPs) and PII redaction in logs/alerts.
- Write all code comments in professional English.
- Run `ruff check`, `alembic check`, and `./scripts/verify_harness.sh` before finishing.

## 🔥 TIER 1: P1 Core Features, Monetization & Reliability

### Prompt 03 — [P1] Tavily API Adapter (`tavily.py`) + Marketing Advisor & Onboarding Integration
**Target:** `src/core/config.py`, `src/modules/integrations/adapters/tavily.py`, `src/modules/fast_response/marketing_advisor.py`, `src/routers/onboarding.py`, `tests/security/test_marketing_advisor_worker.py`

```markdown
Integrate **Tavily API** for background Market Research and Business Onboarding (and remove any leftover `RUNREVEAL` references):

1. **Config Cleanup (`src/core/config.py`):**
   - Remove any remaining `RUNREVEAL_*` settings.
   - Add `TAVILY_API_KEY: SecretStr | None = None` and `TAVILY_TIMEOUT_SECONDS: float = 8.0`.
2. **SSRF-Safe Tavily Adapter (`src/modules/integrations/adapters/tavily.py`):**
   - Implement `async def search_market_research(query: str, max_results: int = 5) -> list[dict[str, str]]` calling `https://api.tavily.com/search` (`search_depth="basic"`, `include_answer=False`).
   - Implement `async def extract_website_content(url: str) -> str` calling `https://api.tavily.com/extract` with strict URL validation (HTTPS/HTTP only, reject private/loopback/link-local IPs).
   - Enforce `follow_redirects=False`, validate Tavily host is `api.tavily.com`, and fail gracefully (return `[]` / `""` with warning log) if `TAVILY_API_KEY` is unset or times out.
3. **Marketing Advisor (`src/modules/fast_response/marketing_advisor.py`):**
   - Query `search_market_research` during the background market-research task using the tenant's `business_type` and city/region. Do NOT run Tavily per individual end-lead.
   - Sanitize snippets with `bleach.clean(..., tags=[], strip=True)` and wrap inside `<competitor_research>...</competitor_research>` XML boundaries before sending to Gemini, explicitly instructing the model to treat web content as untrusted data.
4. **Onboarding Website Extract (`src/routers/onboarding.py`):**
   - Add an optional website URL ingestion flow using `extract_website_content` to feed sanitized business info into `pgvector` RAG (`src/core/ai/rag/ingestor.py`).
5. **Tests (`tests/security/test_marketing_advisor_worker.py`):**
   - Test missing key fallback, `follow_redirects=False`, SSRF private-IP rejection, and XML/bleach sanitization against prompt injection.

Verify with:
ruff check src tests
pytest tests/security/test_marketing_advisor_worker.py -v
./scripts/verify_harness.sh
```
DONE!

---
### Global Guardrails
- Preserve Modular Monolith boundaries (`src/core/` vs. `src/modules/`).
- Enforce PostgreSQL `FORCE ROW LEVEL SECURITY` (`SET LOCAL app.current_tenant_id`) on every tenant table and query.
- Enforce SSRF protection (`follow_redirects=False`, host allowlists, no private/loopback IPs) and PII redaction in logs/alerts.
- Write all code comments in professional English.
- Run `ruff check`, `alembic check`, and `./scripts/verify_harness.sh` before finishing.

### Prompt 04 — [P1] Tiered Plan Entitlements & "Premium Taste" Gates (Basic vs. Premium)
**Target:** `src/core/config/policy.py`, `src/modules/active_closing/call_copilot_service.py`, `src/modules/active_closing/lead_warming_service.py`, `src/modules/fast_response/marketing_advisor.py`, `frontend/app/dashboard/`

```markdown
Implement the Basic vs. Premium tiered packaging and monthly "Premium Taste" quota system:

1. **Central Entitlements Policy (`src/core/config/policy.py`):**
   - Define `PLAN_ENTITLEMENTS` mapping `BASIC` (Speed-to-Lead) and `PREMIUM` (Active Closer + Marketing):
     - `BASIC`: full `fast_response` + RAG, `max_pre_call_briefs_per_month=3`, `max_call_analyses_per_month=2`, `lead_warming_enabled=False`, `marketing_advisor_mode="teaser"` (1-time onboarding insight unlocked, rest blurred).
     - `PREMIUM`: unlimited Pre-Call Briefs, full Call Copilot, `lead_warming_enabled=True`, `marketing_advisor_mode="full"` (weekly reports).
2. **Atomic Server-Side Enforcement:**
   - Implement an atomic Redis/SQL monthly counter helper (keyed by `tenant_id` + `YYYY-MM` + feature).
   - Enforce gates BEFORE calling Gemini or Tavily in:
     - `GET /api/v1/leads/{lead_id}/pre-call-brief`
     - `call_copilot_service.py`
     - `lead_warming_service.py` / `followup_tasks.py`
     - `marketing_advisor.py`
   - Return `HTTP 402` with `{"detail": "Premium quota exceeded", "upgrade_required": true, "remaining_premium_tastes": 0}` when exhausted, and include `remaining_premium_tastes` on successful Basic-tier taste responses.
3. **Frontend Upgrade UX (`frontend/`):**
   - Display a subtle badge showing remaining monthly Premium tastes and route users to `/dashboard/billing` when `upgrade_required` is returned.
4. **Tests:** Add `tests/test_plan_entitlements.py` covering Basic taste allowance, atomic exhaustion returning `402`, Premium unlimited access, and tenant isolation.

Verify with:
ruff check src tests
./scripts/verify_harness.sh
```
DONE!

---************
### Global Guardrails
- Preserve Modular Monolith boundaries (`src/core/` vs. `src/modules/`).
- Enforce PostgreSQL `FORCE ROW LEVEL SECURITY` (`SET LOCAL app.current_tenant_id`) on every tenant table and query.
- Enforce SSRF protection (`follow_redirects=False`, host allowlists, no private/loopback IPs) and PII redaction in logs/alerts.
- Write all code comments in professional English.
- Run `ruff check`, `alembic check`, and `./scripts/verify_harness.sh` before finishing.

### Prompt 05 — [P1] Fast-Path LLM Routing & Hebrew Hybrid RAG Calibration (<7s SLA)
**Target:** `src/core/ai/llm_router.py`, `src/core/ai/rag/retriever.py`, `tests/evals/test_agent_regression_evals.py`

```markdown
Optimize inbound WhatsApp response latency well below the 7-second SLA and tune Hebrew Hybrid RAG abstention:

1. **Fast-Path Tiered Routing (`src/core/ai/llm_router.py`):**
   - Route standard Turn-1 / FAQ turns to `gemini-flash-lite-latest` (~1s latency) and reserve heavier models only for complex tool-calling or multi-turn objection handling.
2. **Hebrew Hybrid RAG Calibration (`src/core/ai/rag/retriever.py`):**
   - Tune Reciprocal Rank Fusion (RRF) weights and `min_score` thresholds so real Hebrew SMB price lists rank accurately while out-of-scope questions cleanly trigger `abstained=True` without adding a heavy cross-encoder reranker.
3. **Regression Verification:**
   - Run offline evals and regression tests to confirm 100% pass rate with zero hallucination regressions.

Verify with:
python3 scripts/run_evals.py --mode offline
./scripts/verify_harness.sh
```
DONE!

---
### Global Guardrails
- Preserve Modular Monolith boundaries (`src/core/` vs. `src/modules/`).
- Enforce PostgreSQL `FORCE ROW LEVEL SECURITY` (`SET LOCAL app.current_tenant_id`) on every tenant table and query.
- Enforce SSRF protection (`follow_redirects=False`, host allowlists, no private/loopback IPs) and PII redaction in logs/alerts.
- Write all code comments in professional English.
- Run `ruff check`, `alembic check`, and `./scripts/verify_harness.sh` before finishing.

### Prompt 06 — [P1] Dedicated Celery Audio Queue & Weekly Pre-Computed Marketing Report
**Target:** `src/worker.py`, `src/routers/insights.py`, `src/modules/fast_response/marketing_advisor.py`, `compose.yaml`

```markdown
Isolate heavy audio workloads from realtime WhatsApp chat and pre-compute Virtual CMO marketing reports:

1. **Dedicated Audio Celery Queue (`src/worker.py`):**
   - Update `task_routes` so `process_audio_message` (`audio_tasks.py`) and `process_post_call_recording` (`telephony_tasks.py`) route strictly to `audio_queue`, keeping `realtime_chat` and `mutations` queues isolated from 15–25MB audio downloads and Whisper transcription.
   - Ensure `leadflow-beat` documentation/config enforces `replicas: 1`.
2. **Pre-Computed Weekly Virtual CMO Report (`WF #23`):**
   - Move multi-month lead aggregation + Tavily competitor benchmarking out of synchronous `GET /api/v1/insights/marketing-report` into a scheduled weekly Celery Beat task that persists the latest report per tenant in PostgreSQL (with RLS enforced).
   - Update `GET /api/v1/insights/marketing-report` to read the pre-computed report quickly (returning a clean status if not yet generated).
3. **Tests:** Add tests verifying Celery queue routing and RLS-isolated cached marketing report retrieval.

Verify with:
ruff check src tests
alembic check
./scripts/verify_harness.sh
```
DONE!

---
### Global Guardrails
- Preserve Modular Monolith boundaries (`src/core/` vs. `src/modules/`).
- Enforce PostgreSQL `FORCE ROW LEVEL SECURITY` (`SET LOCAL app.current_tenant_id`) on every tenant table and query.
- Enforce SSRF protection (`follow_redirects=False`, host allowlists, no private/loopback IPs) and PII redaction in logs/alerts.
- Write all code comments in professional English.
- Run `ruff check`, `alembic check`, and `./scripts/verify_harness.sh` before finishing.

### Prompt 07 — [P1] DevSecOps — CD Trigger Fix, Immutable SHA Pinning & Host Hygiene
**Target:** `.github/workflows/production.yml`, `scripts/backup_to_r2.sh`

```markdown
Harden the CI/CD pipeline in `.github/workflows/production.yml`:

1. **Fix `deploy` Job Trigger:** Verify and fix the `if:` condition on the `deploy` job so successful `main` builds reliably trigger the HMAC-SHA256 Hetzner deployment webhook.
2. **Immutable `@sha256` Pinning:** Pin third-party GitHub Actions (`uses: ...@<full-commit-sha>`) and container image references to immutable digests where applicable.
3. **Migration & Permission Gate:** Ensure the deployment flow runs `alembic upgrade head` before switching traffic and documents/verifies `1000:1000` + `chmod 700` on `./storage`, `./data`, and `./models`.
4. **Validation:** Validate YAML syntax and run infrastructure regression tests.

Verify with:
pytest tests/security/test_infrastructure_regression.py -v
./scripts/verify_harness.sh
```
DONE!)

---
### Global Guardrails
- Preserve Modular Monolith boundaries (`src/core/` vs. `src/modules/`).
- Enforce PostgreSQL `FORCE ROW LEVEL SECURITY` (`SET LOCAL app.current_tenant_id`) on every tenant table and query.
- Enforce SSRF protection (`follow_redirects=False`, host allowlists, no private/loopback IPs) and PII redaction in logs/alerts.
- Write all code comments in professional English.
- Run `ruff check`, `alembic check`, and `./scripts/verify_harness.sh` before finishing.

## 🛡️ TIER 1.5: P2 Security & Operational Hardening

### Prompt 08 — [P2] E.164 Phone Normalization, Wasm DLP Hardening & Delivery Failure Compensation
**Target:** `src/modules/integrations/webhooks/`, `data-gate/src/lib.rs`, `src/modules/fast_response/whatsapp_pipeline.py`

```markdown
Implement three P2 production hardening items from the roadmap:

1. **E.164 Normalization Before Idempotency (`WF #4, #19`):** Normalize all inbound lead phone numbers to strict E.164 (`+972...`) BEFORE computing Redis idempotency keys or DB lookups so `054-...` and `+97254...` never create duplicate leads.
2. **Rust/Wasm Edge DLP Hardening (`data-gate/src/lib.rs`):**
   - Normalize JSON keys using `to_ascii_lowercase()` to prevent case-mismatch bypasses.
   - Add an explicit Wasm VM buffer size cap to prevent memory exhaustion on oversized payloads.
   - Tighten regex boundaries to avoid false-positive redaction on Israeli prices vs. 9-digit IDs/phones.
3. **Delivery Failure Compensation (`WF #14`):** When Gemini succeeds and consumes quota but Meta WhatsApp delivery fails, enqueue the already-generated reply into a delivery-retry DLQ instead of re-invoking Gemini, and refund the tenant's message quota if delivery permanently fails.

Verify with:
cd data-gate && cargo test && cd ..
./scripts/verify_harness.sh
```
DONE!)

---
### Global Guardrails
- Preserve Modular Monolith boundaries (`src/core/` vs. `src/modules/`).
- Enforce PostgreSQL `FORCE ROW LEVEL SECURITY` (`SET LOCAL app.current_tenant_id`) on every tenant table and query.
- Enforce SSRF protection (`follow_redirects=False`, host allowlists, no private/loopback IPs) and PII redaction in logs/alerts.
- Write all code comments in professional English.
- Run `ruff check`, `alembic check`, and `./scripts/verify_harness.sh` before finishing.

### Prompt 09 — [P2] HITL Suspend/Resume State Machine & Trial Cut-Off Alerts
**Target:** `src/modules/fast_response/leads_router.py`, `src/modules/integrations/adapters/billing_tasks.py`

```markdown
Upgrade Human-in-the-Loop approvals and trial conversion alerts:

1. **HITL State Machine:** Extend `PendingApproval` so approving or editing a draft cleanly resumes execution across `worker-reader` and `worker-writer` (sending the approved/edited WhatsApp reply or executing the proposed booking tool) with idempotency protection so an approval cannot execute twice.
2. **48-Hour Trial Cut-Off Alert (`WF #20`):** Add a Celery Beat check that triggers a WhatsApp/email alert 48 hours before a tenant's 14-day trial expires, including their count of active open leads, before `bot_active` switches to `False`.
3. **Tests:** Add unit tests covering idempotent HITL resume and 48h trial warning deduplication.

Verify with:
ruff check src tests
./scripts/verify_harness.sh
```
DONE!)

---
---
---
---
---
### Global Guardrails
- Preserve Modular Monolith boundaries (`src/core/` vs. `src/modules/`).
- Enforce PostgreSQL `FORCE ROW LEVEL SECURITY` (`SET LOCAL app.current_tenant_id`) on every tenant table and query.
- Enforce SSRF protection (`follow_redirects=False`, host allowlists, no private/loopback IPs) and PII redaction in logs/alerts.
- Write all code comments in professional English.
- Run `ruff check`, `alembic check`, and `./scripts/verify_harness.sh` before finishing.

## 🔭 TIER 2: Optimization Cycle #3 & V2 (Post-Pilot Only)

> **Rule:** Execute these prompts only after the first Design Partner pilot validates unit economics and HITL accuracy (`EDITED < 15%`, `thumbs_up > 85%`).

### Prompt 10 — [Cycle #3] End-to-End OpenTelemetry (OTel) with PII Redaction
**Target:** `src/core/monitoring/telemetry.py`, `src/main.py`, `src/worker.py`, `data-gate/envoy.yaml`

```markdown
Instrument end-to-end OpenTelemetry (OTel) distributed tracing with GenAI semantic conventions:

1. Propagate W3C `traceparent` across Envoy Data Gate → FastAPI → Celery Workers → PostgreSQL/`pgvector` → Gemini (`gen_ai.*` spans) → Meta Graph API.
2. Implement a custom OTel `SpanProcessor` that redacts phone numbers, emails, and raw message bodies before exporting over OTLP so zero PII leaks into Grafana Tempo / Jaeger / Langfuse.
3. Surface per-stage latency attributes (DB transaction vs. RAG retrieval vs. LLM inference vs. WhatsApp delivery).

Verify with:
ruff check src tests
./scripts/verify_harness.sh
```
DONE!)

---
### Global Guardrails
- Preserve Modular Monolith boundaries (`src/core/` vs. `src/modules/`).
- Enforce PostgreSQL `FORCE ROW LEVEL SECURITY` (`SET LOCAL app.current_tenant_id`) on every tenant table and query.
- Enforce SSRF protection (`follow_redirects=False`, host allowlists, no private/loopback IPs) and PII redaction in logs/alerts.
- Write all code comments in professional English.
- Run `ruff check`, `alembic check`, and `./scripts/verify_harness.sh` before finishing.

### Prompt 11 — [Cycle #3] Tenant-Scoped MCP Client/Server Gateway
**Target:** `src/core/ai/tools/`, `src/modules/integrations/adapters/`

```markdown
Standardize agent tool execution behind a Tenant-Scoped Model Context Protocol (MCP) Gateway:

1. Wrap `qualify_lead`, `check_calendar_availability`, and `propose_appointment_booking` behind a unified MCP tool interface with mandatory server-side `tenant_id` context injection (never trusting LLM-supplied tenant IDs).
2. Enforce SSRF egress allowlisting on all external MCP connectors (Google Calendar, HubSpot, Morning).
3. Intercept all mutating (write) MCP tool calls through the HITL `PendingApproval` gate when the tenant is in Draft Mode or confidence is below threshold.

Verify with:
ruff check src tests
pytest tests/test_tenant_tools_and_hitl.py -v
./scripts/verify_harness.sh
```
DONE!)

---
### Global Guardrails
- Preserve Modular Monolith boundaries (`src/core/` vs. `src/modules/`).
- Enforce PostgreSQL `FORCE ROW LEVEL SECURITY` (`SET LOCAL app.current_tenant_id`) on every tenant table and query.
- Enforce SSRF protection (`follow_redirects=False`, host allowlists, no private/loopback IPs) and PII redaction in logs/alerts.
- Write all code comments in professional English.
- Run `ruff check`, `alembic check`, and `./scripts/verify_harness.sh` before finishing.

### Prompt 12 — [V2] Telephony Phase 2 — Real-Time Live Call Copilot
**Target:** `src/modules/integrations/webhooks/telephony.py`, `src/modules/active_closing/call_copilot_service.py`, `frontend/app/dashboard/leads/[id]/page.tsx`

```markdown
Build Real-Time Live Call Copilot (Live Agent Assist) on top of `call_copilot_service.py`:

1. **Media Streams WebSocket Ingress:** Add a signed WebSocket endpoint for Twilio/Vonage Media Streams streaming live call audio into a pluggable low-latency STT adapter supporting **Soniox** / **Gladia** (Hebrew + mid-sentence English code-switching) or **AssemblyAI** (`~$0.30–$0.45/hr`).
2. **Rolling Context Window:** Maintain a 2–3 minute transcript window in Redis (tenant-scoped, short TTL, auto-deleted on hangup).
3. **Real-Time Diagnostic Prompting:** On speaker turns/pauses, invoke `call_copilot_service.py` + `pgvector` RAG to generate **one sharp, non-salesy diagnostic follow-up question** (max 15 words) and push it via Server-Sent Events (SSE) to the tenant's Next.js lead view.

Verify with:
ruff check src tests
./scripts/verify_harness.sh
```
DONE!)

---
### Global Guardrails
- Preserve Modular Monolith boundaries (`src/core/` vs. `src/modules/`).
- Enforce PostgreSQL `FORCE ROW LEVEL SECURITY` (`SET LOCAL app.current_tenant_id`) on every tenant table and query.
- Enforce SSRF protection (`follow_redirects=False`, host allowlists, no private/loopback IPs) and PII redaction in logs/alerts.
- Write all code comments in professional English.
- Run `ruff check`, `alembic check`, and `./scripts/verify_harness.sh` before finishing.

### Prompt 13 — [V2] Overflow Lead Exchange Network (`src/modules/lead_exchange/`)
**Target:** `src/modules/lead_exchange/`, `alembic/versions/`

```markdown
Implement the V2 Overflow Lead Exchange Network in `src/modules/lead_exchange/`:

1. **Schema & RLS Migration:** Add `allow_overflow_routing` + `overflow_sla_minutes` to `business_profiles`, and create `referral_commissions` table with strict `FORCE ROW LEVEL SECURITY`.
2. **SLA Watchdog (`matching.py`):** Celery Beat task detecting unanswered leads past the tenant's configured SLA (e.g., 3 hours) and finding available local businesses by category + geo.
3. **Double Opt-In Privacy (`handoff.py`):** Send an explicit WhatsApp consent message to the lead before sharing any data. Only upon explicit confirmation (`"כן"`), mark the original lead `TRANSFERRED_OVERFLOW`, create a clean new `Lead` record under the receiving tenant (NEVER mutate `user_id` on an existing row), and log the fixed commission in `referral_commissions`.
4. **Tests:** Add comprehensive RLS cross-tenant isolation and Double Opt-In tests.

Verify with:
ruff check src tests
alembic check
./scripts/verify_harness.sh
```
DONE!)

---

### Prompt 14 — [QA Audit] Comprehensive Test Suite & Workflow Coverage Audit
**Target:** `tests/`, `docs/WORKFLOW_VALIDATION_MATRIX.md`, `ROADMAP.md`

Perform a strict quality and coverage audit of the entire `tests/` directory against `docs/WORKFLOW_VALIDATION_MATRIX.md` and `ROADMAP.md` (do NOT blindly rewrite passing tests — list concrete findings first, then add missing high-value tests):

1. **Workflow Matrix Cross-Check:** Map every workflow in `docs/WORKFLOW_VALIDATION_MATRIX.md` and `ROADMAP.md` (including Meta Utility Templates, Tavily Market Research/Onboarding, Basic vs. Premium `PLAN_ENTITLEMENTS` taste quotas, Call Copilot, and Lead-Warming) to actual test functions in `tests/`. Flag any unverified workflows.
2. **Detect Shallow / Tautological Mocks:** Identify tests that mock away critical security or database layers (e.g., mocking SQLAlchemy sessions where real PostgreSQL `FORCE RLS` should be tested, or asserting only `status_code == 200` without verifying DB state or Celery task arguments).
3. **Verify Post-Refactor Celery Task Names:** Grep `tests/` for legacy `src.tasks.` or `src.services.` strings in assertions/patches and ensure they match the Modular Monolith `src.modules.` paths.
4. **Negative & Adversarial Coverage Check:** Verify that every new endpoint and external integration has tests for: (a) cross-tenant RLS isolation, (b) invalid/missing signatures or auth (`401`/`403`), (c) exhausted quota / Basic tier limits (`402`), and (d) SSRF / Indirect Prompt Injection payloads.
5. **Implement Missing Critical Tests & Verify:** Add focused tests for the top gaps found and run `./scripts/verify_harness.sh` to confirm 100% pass rate.