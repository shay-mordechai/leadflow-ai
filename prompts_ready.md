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
### Prompt 07
Fix the two CI test failures in `.github/workflows/production.yml` and complete Prompt 07 DevSecOps hardening:

1. **Fix SQLite `:memory:` Table Creation in Fixtures:**
   - In `tests/test_call_copilot.py` and `tests/test_lead_warming_lifecycle.py` (inside their `db_session` fixtures), ensure `if engine.dialect.name == "sqlite": Base.metadata.create_all(bind=engine)` runs before querying `PhoneNumber` or `User` so `DATABASE_URL=sqlite+aiosqlite:///:memory:` in GitHub Actions never fails with `no such table`.
2. **Align Gemini Timeout Assertions (`tests/security/test_ai_llm_security.py`):**
   - Ensure both timeout assertions check `== 7000` (not `15_000`).
3. **Harden `.github/workflows/production.yml` (Prompt 07):**
   - Verify and fix the `if:` condition on the `deploy` job so successful `main` runs reliably trigger the HMAC-SHA256 Hetzner deployment webhook.
   - Pin third-party GitHub Actions (`uses: ...@<full-commit-sha>`) and container image references to immutable digests where applicable.
   - Ensure the deployment flow runs `alembic upgrade head` before switching traffic and documents/verifies `1000:1000` + `chmod 700` host permissions on `./storage`, `./data`, and `./models`.

Verify by running both with SQLite in-memory (matching CI) and with the full harness:
DATABASE_URL="sqlite+aiosqlite:///:memory:" pytest tests/test_call_copilot.py tests/test_lead_warming_lifecycle.py tests/security/test_ai_llm_security.py -v
./scripts/verify_harness.sh
DONE!

---
# 🤖 LeadFlow AI — Upgraded Execution Prompts (`Prompts 08–14`)

> **Execution Rules:** Run one prompt per branch (`git checkout -b <branch>`). Every prompt must satisfy the **Global Guardrails** below and pass `./scripts/verify_harness.sh` before merging to `main`.

---

## 🛡️ TIER 1.5: P2 Security & Operational Hardening
### Global Guardrails
1. **Modular Monolith Boundaries:** Keep shared infrastructure in `src/core/` and domain logic isolated inside `src/modules/{fast_response,active_closing,integrations,lead_exchange}/`. Never introduce legacy `src/services/` or `src/tasks/` imports.
2. **Tenant Isolation (`FORCE RLS`):** Every new table or query must enforce PostgreSQL `FORCE ROW LEVEL SECURITY` (`SET LOCAL app.current_tenant_id`) and grant least-privilege access to `leadflow_reader` / `leadflow_writer`.
3. **CI SQLite & Harness Compatibility:** Any test fixture using `SessionLocal()` must run `if engine.dialect.name == "sqlite": Base.metadata.create_all(bind=engine)` so `DATABASE_URL=sqlite+aiosqlite:///:memory:` in GitHub Actions never fails with `no such table`.
4. **Network, LLM & PII Safety:** Enforce `follow_redirects=False` and host/IP allowlists on outbound calls, keep Gemini HTTP timeout at `7000ms`, sanitize external text with `bleach` + XML boundaries, and redact PII in all logs/telemetry.
5. **Code Comments:** Write all code comments in professional English.
### Prompt 08 — [P2] E.164 Phone Normalization, Wasm DLP Hardening & Delivery Failure Compensation
**Branch:** `hardening/p2-e164-wasm-dlq`  
**Target:** `src/core/security/validation.py`, `src/modules/integrations/webhooks/`, `data-gate/src/lib.rs`, `src/modules/fast_response/whatsapp_pipeline.py`

```markdown
Implement three P2 production hardening controls while obeying all Global Guardrails:

1. **Strict E.164 Normalization Before Idempotency (`WF #4, #19`):**
   - Create/use a single canonical E.164 normalizer (`+972...`) in `src/core/security/validation.py` and invoke it across all lead ingestion webhooks (`marketing.py`, `facebook.py`, `campaign.py`, `generic.py`, `leads_router.py`) BEFORE computing Redis `SET NX` idempotency keys or querying PostgreSQL so `054-1234567` and `+972541234567` map to the exact same key and never create duplicate leads.
2. **Rust/Wasm Edge DLP Hardening (`data-gate/src/lib.rs`, `WF #22, #28`):**
   - Normalize JSON keys with `to_ascii_lowercase()` before matching sensitive field names to eliminate case-mismatch bypasses (e.g., `ApiKey` vs `api_key`).
   - Enforce an explicit maximum Wasm response buffer cap (e.g., 2 MiB) failing closed on oversized payloads to prevent VM memory exhaustion.
   - Tighten regex boundaries so Israeli currency/price strings (e.g., `₪1,200` or `1200 ש"ח`) are not falsely redacted as 9-digit IDs or phone numbers.
3. **Delivery Failure Compensation (`WF #14`):**
   - In `src/modules/fast_response/whatsapp_pipeline.py`, when Gemini succeeds and consumes monthly message quota but Meta WhatsApp API delivery fails, enqueue the already-generated reply into a dedicated delivery-retry task/DLQ (`mutations` queue) instead of re-invoking Gemini.
   - Only refund the tenant's message credit (`_release_ai_message_credit`) after final retry exhaustion.
4. **Tests:**
   - Add Rust unit tests in `data-gate/src/lib.rs` for uppercase JSON key redaction, buffer cap enforcement, and Israeli price non-redaction.
   - Add Python tests verifying E.164 deduplication across `054` vs `+97254` and quota preservation during transient WhatsApp delivery retries.

Verify with:
cd data-gate && cargo test && cd ..
ruff check src tests && ruff format --check src tests
STORAGE_DIR=/tmp/leadflow-storage PATH="$PWD/venv/bin:$PATH" ./scripts/verify_harness.sh
```
DONE!
---
### Global Guardrails
1. **Modular Monolith Boundaries:** Keep shared infrastructure in `src/core/` and domain logic isolated inside `src/modules/{fast_response,active_closing,integrations,lead_exchange}/`. Never introduce legacy `src/services/` or `src/tasks/` imports.
2. **Tenant Isolation (`FORCE RLS`):** Every new table or query must enforce PostgreSQL `FORCE ROW LEVEL SECURITY` (`SET LOCAL app.current_tenant_id`) and grant least-privilege access to `leadflow_reader` / `leadflow_writer`.
3. **CI SQLite & Harness Compatibility:** Any test fixture using `SessionLocal()` must run `if engine.dialect.name == "sqlite": Base.metadata.create_all(bind=engine)` so `DATABASE_URL=sqlite+aiosqlite:///:memory:` in GitHub Actions never fails with `no such table`.
4. **Network, LLM & PII Safety:** Enforce `follow_redirects=False` and host/IP allowlists on outbound calls, keep Gemini HTTP timeout at `7000ms`, sanitize external text with `bleach` + XML boundaries, and redact PII in all logs/telemetry.
5. **Code Comments:** Write all code comments in professional English.
### Prompt 09 — [P2] HITL Suspend/Resume State Machine & 48h Trial Cut-Off Alerts
**Branch:** `feat/hitl-resume-and-trial-alerts`  
**Target:** `src/modules/fast_response/leads_router.py`, `src/modules/integrations/adapters/billing_tasks.py`, `tests/test_tenant_tools_and_hitl.py`

```markdown
Upgrade Human-in-the-Loop approvals and trial conversion alerts while obeying all Global Guardrails:

1. **Idempotent HITL Suspend/Resume State Machine (`PendingApproval`):**
   - Extend the approval resolution flow in `src/modules/fast_response/leads_router.py` (`POST /api/v1/leads/approvals/{approval_id}`) using an atomic conditional SQL update (`WHERE id = :id AND status = 'PENDING' RETURNING ...`) so approving or editing a draft can NEVER execute twice under concurrent clicks.
   - Upon `APPROVED` or `EDITED`, immediately dispatch the approved/edited WhatsApp reply (via `whatsapp_adapter`, respecting the 24h window / utility template rules) or execute the suspended booking action, and record an audit trail entry.
2. **48-Hour Trial Cut-Off Alert (`WF #20`):**
   - Add a Celery Beat task in `src/modules/integrations/adapters/billing_tasks.py` checking tenants whose 14-day trial expires within the next 48 hours (`SubscriptionStatus.TRIAL`).
   - Query the tenant's active open leads count (under `SET LOCAL app.current_tenant_id`), deduplicate via Redis `SET NX` (72h TTL per tenant), and dispatch an email/WhatsApp conversion alert summarizing their active open leads before `bot_active` switches to `False`.
3. **Tests:**
   - Add tests in `tests/test_tenant_tools_and_hitl.py` and `tests/security/test_grace_period_and_webhook.py` verifying (a) double-approval returns `409 Conflict` without double-sending WhatsApp messages, and (b) 48h trial alert fires once with accurate open-lead count.

Verify with:
ruff check src tests && ruff format --check src tests
STORAGE_DIR=/tmp/leadflow-storage PATH="$PWD/venv/bin:$PATH" ./scripts/verify_harness.sh
```
DONE!
---

## 🔭 TIER 2: Optimization Cycle #3 & V2 (Post-Pilot Only)

> **Gate:** Execute Prompts 10–13 only after Design Partner pilot KPIs are met (`EDITED < 15%`, `thumbs_up > 85%`).

### Global Guardrails (Mandatory for Prompts 08–14)
1. **Modular Monolith Boundaries:** Keep shared infrastructure in `src/core/` and domain logic isolated inside `src/modules/{fast_response,active_closing,integrations,lead_exchange}/`. Never introduce legacy `src/services/` or `src/tasks/` imports.
2. **Tenant Isolation (`FORCE RLS`):** Every new table or query must enforce PostgreSQL `FORCE ROW LEVEL SECURITY` (`SET LOCAL app.current_tenant_id`) and grant least-privilege access to `leadflow_reader` / `leadflow_writer`.
3. **CI SQLite & Harness Compatibility:** Any test fixture using `SessionLocal()` must run `if engine.dialect.name == "sqlite": Base.metadata.create_all(bind=engine)` so `DATABASE_URL=sqlite+aiosqlite:///:memory:` in GitHub Actions never fails with `no such table`.
4. **Network, LLM & PII Safety:** Enforce `follow_redirects=False` and host/IP allowlists on outbound calls, keep Gemini HTTP timeout at `7000ms`, sanitize external text with `bleach` + XML boundaries, and redact PII in all logs/telemetry.
5. **Code Comments:** Write all code comments in professional English.
### Prompt 10 — [Cycle #3] End-to-End OpenTelemetry (OTel) with PII Redaction
**Branch:** `obs/otel-pii-redacted-tracing`  
**Target:** `src/core/monitoring/telemetry.py`, `src/main.py`, `src/worker.py`, `data-gate/envoy.yaml`

```markdown
Instrument end-to-end OpenTelemetry (OTel) distributed tracing with GenAI semantic conventions while obeying all Global Guardrails:

1. **W3C Context Propagation:** Propagate `traceparent` headers across Envoy Data Gate (`data-gate/envoy.yaml`) → FastAPI (`src/main.py`) → Celery task headers (`src/worker.py`) → PostgreSQL/`pgvector` → Gemini (`gen_ai.system`, `gen_ai.request.model`, `gen_ai.usage.*`) → Meta Graph API.
2. **Zero-PII `SpanProcessor` (`src/core/monitoring/telemetry.py`):** Implement a custom OTel `SpanProcessor` that scrubs phone numbers, email addresses, tokens, and raw WhatsApp message bodies from all span attributes/events before OTLP export.
3. **Stage Latency Breakdown:** Emit explicit child spans/attributes for `db.transaction_ms`, `rag.retrieval_ms`, `llm.inference_ms`, and `whatsapp.delivery_ms` with safe fallback (no-op exporter) when `OTEL_EXPORTER_OTLP_ENDPOINT` is unset.
4. **Tests:** Add unit tests proving `SpanProcessor` redacts Israeli phone numbers (`+972...` / `05...`) and emails from exported spans, and verifying no-op startup without an OTLP collector.

Verify with:
ruff check src tests && ruff format --check src tests
STORAGE_DIR=/tmp/leadflow-storage PATH="$PWD/venv/bin:$PATH" ./scripts/verify_harness.sh
```

---

### Prompt 11 — [Cycle #3] Tenant-Scoped MCP Client/Server Gateway
**Branch:** `arch/tenant-scoped-mcp-gateway`  
**Target:** `src/core/ai/tools/`, `src/modules/integrations/adapters/`, `tests/test_tenant_tools_and_hitl.py`

```markdown
Standardize agent tool execution behind a Tenant-Scoped Model Context Protocol (MCP) Gateway while obeying all Global Guardrails:

1. **Unified MCP Tool Registry (`src/core/ai/tools/registry.py`):** Wrap `qualify_lead`, `check_calendar_availability`, and `propose_appointment_booking` (plus extensible external connectors) behind a typed MCP tool interface (`read_only: bool`, JSON Schema input validation).
2. **Server-Side Tenant Context Injection:** Bind `tenant_id` strictly from the authenticated server closure—strip or reject any LLM-generated `tenant_id` / `user_id` argument to prevent confused-deputy cross-tenant tool calls.
3. **SSRF Allowlist & Automatic HITL Interception:** Validate external MCP connector endpoints against an HTTPS domain allowlist (`follow_redirects=False`), and automatically intercept any tool marked `read_only=False` into `PendingApproval` when the tenant is in HITL Draft Mode or confidence is below threshold.
4. **Tests:** Expand `tests/test_tenant_tools_and_hitl.py` to test cross-tenant `tenant_id` override rejection, SSRF URL blocking, and automatic HITL interception on mutating MCP tools.

Verify with:
ruff check src tests && ruff format --check src tests
STORAGE_DIR=/tmp/leadflow-storage PATH="$PWD/venv/bin:$PATH" ./scripts/verify_harness.sh
```

---

### Prompt 12 — [V2] Telephony Phase 2 — Real-Time Live Call Copilot
**Branch:** `feat/v2-live-call-copilot`  
**Target:** `src/modules/integrations/webhooks/telephony.py`, `src/modules/active_closing/call_copilot_service.py`, `frontend/app/dashboard/leads/[id]/page.tsx`

```markdown
Build Real-Time Live Call Copilot (Live Agent Assist) on top of `call_copilot_service.py` while obeying all Global Guardrails:

1. **Signed Media Streams WebSocket (`src/modules/integrations/webhooks/telephony.py`):** Add a WebSocket endpoint for Twilio/Vonage Media Streams with HMAC signature verification, Premium-tier `PLAN_ENTITLEMENTS` enforcement, and a pluggable low-latency streaming STT adapter (**Soniox** / **Gladia** for Hebrew + English code-switching, or **AssemblyAI**).
2. **Ephemeral Redis Context Window:** Maintain a rolling 2–3 minute transcript buffer in Redis (`tenant:{id}:live_call:{call_sid}`, 15-minute max TTL, explicitly deleted on `stop` / hangup event).
3. **Real-Time Diagnostic Question Stream (SSE):** On speaker pauses, invoke `call_copilot_service.py` + `pgvector` RAG (using fast-path Gemini routing) to generate **one sharp, non-salesy diagnostic follow-up question** (max 15 words) and stream it via Server-Sent Events (SSE) to `frontend/app/dashboard/leads/[id]/page.tsx`.
4. **Tests:** Add tests verifying WebSocket auth rejection on invalid signature, Premium plan gate (`402`), Redis buffer cleanup on hangup, and <=15-word diagnostic prompt output.

Verify with:
ruff check src tests && ruff format --check src tests
STORAGE_DIR=/tmp/leadflow-storage PATH="$PWD/venv/bin:$PATH" ./scripts/verify_harness.sh
```

---

### Prompt 13 — [V2] Overflow Lead Exchange Network (`src/modules/lead_exchange/`)
**Branch:** `feat/v2-overflow-lead-exchange`  
**Target:** `src/modules/lead_exchange/`, `alembic/versions/`, `src/core/database/models.py`

```markdown
Implement the V2 Overflow Lead Exchange Network in `src/modules/lead_exchange/` while obeying all Global Guardrails:

1. **Schema & `FORCE RLS` Migration:**
   - Add `allow_overflow_routing` (bool, default `False`) and `overflow_sla_minutes` (int, default `180`) to `business_profiles`.
   - Create `referral_commissions` table (`id`, `source_tenant_id`, `receiving_tenant_id`, `lead_id`, `amount_agorot`, `status`, `created_at`) with PostgreSQL `ENABLE` + `FORCE ROW LEVEL SECURITY` scoped to participating tenants and least-privilege DB role grants.
2. **SLA Watchdog (`src/modules/lead_exchange/matching.py`):**
   - Celery Beat task detecting unanswered leads exceeding `overflow_sla_minutes` for opted-in tenants and matching eligible local businesses by `business_type` and region.
3. **Double Opt-In Privacy & Immutable Handoff (`src/modules/lead_exchange/handoff.py`):**
   - Dispatch an approved Meta Utility Template asking the lead for explicit consent before sharing any details.
   - Only upon explicit confirmation (`"כן"`), mark the original lead `TRANSFERRED_OVERFLOW`, insert a clean new `Lead` record under `receiving_tenant_id` (NEVER mutate `user_id` on an existing row), and record the fixed commission in `referral_commissions`.
4. **Tests:** Add `tests/test_lead_exchange.py` testing Double Opt-In consent gating, immutable RLS-safe lead creation (no cross-tenant `user_id` mutation), and commission ledger integrity.

Verify with:
ruff check src tests && ruff format --check src tests
venv/bin/alembic check
STORAGE_DIR=/tmp/leadflow-storage PATH="$PWD/venv/bin:$PATH" ./scripts/verify_harness.sh
```

---

## 🔍 Quality & Coverage Gate

### Prompt 14 — [QA Audit] Comprehensive Test Suite & Workflow Coverage Audit
**Branch:** `test/workflow-coverage-audit`  
**Target:** `tests/`, `docs/WORKFLOW_VALIDATION_MATRIX.md`, `ROADMAP.md`

```markdown
Perform a strict quality and coverage audit of `tests/` against `docs/WORKFLOW_VALIDATION_MATRIX.md` and `ROADMAP.md` (do NOT rewrite passing tests — audit first, then add focused high-value tests for real gaps):

1. **Workflow Matrix Cross-Check:** Map every workflow in `docs/WORKFLOW_VALIDATION_MATRIX.md` and `ROADMAP.md` (Meta Utility Templates, Tavily Market Research & Onboarding, Basic vs. Premium `PLAN_ENTITLEMENTS` taste quotas, Call Copilot, Lead-Warming, E.164 deduplication, Delivery DLQ, and HITL resume) to concrete test functions in `tests/`. List any unverified workflows.
2. **Detect Shallow / Tautological Mocks:** Flag tests that mock away SQLAlchemy sessions or RLS checks where real DB state/constraints should be verified, or assert only `status_code == 200` without verifying DB side effects or Celery task arguments.
3. **Verify Post-Refactor Module & Celery Task Paths:** Grep `tests/` for legacy `src.tasks.` or `src.services.` strings in patches/assertions and fix any stale paths to match `src.modules.` / `src.core.`.
4. **Negative & Adversarial Coverage Check:** Confirm every new endpoint and external adapter has tests for: (a) cross-tenant RLS isolation, (b) invalid/missing signatures or auth (`401`/`403`), (c) exhausted Basic-tier taste quotas (`402`), and (d) SSRF / Indirect Prompt Injection payloads.
5. **Close Top Gaps & Verify:** Implement missing tests for the highest-risk gaps found (ensuring SQLite `:memory:` fixture compatibility) and run the full verification suite.

Verify with:
ruff check src tests && ruff format --check src tests
venv/bin/alembic check
DATABASE_URL="sqlite+aiosqlite:///:memory:" STORAGE_DIR=/tmp/leadflow-storage PATH="$PWD/venv/bin:$PATH" ./scripts/verify_harness.sh
```