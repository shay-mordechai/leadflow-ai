# 🤖 LeadFlow AI — Agent-Ready Execution Prompts (`prompts_ready.md`)

### Global Guardrails (Mandatory for All Prompts)
1. **Modular Monolith Boundaries:** Keep shared infrastructure in `src/core/` and domain logic isolated inside `src/modules/{fast_response,active_closing,integrations,lead_exchange}/`. Never introduce legacy `src/services/` or `src/tasks/` imports.
2. **Tenant Isolation (`FORCE RLS`):** Every new table or query must enforce PostgreSQL `FORCE ROW LEVEL SECURITY` (`SET LOCAL app.current_tenant_id`) and grant least-privilege access to `leadflow_reader` / `leadflow_writer`.
3. **CI SQLite & Harness Compatibility:** Any test fixture using `SessionLocal()` must run `if engine.dialect.name == "sqlite": Base.metadata.create_all(bind=engine)` so `DATABASE_URL=sqlite+aiosqlite:///:memory:` in GitHub Actions never fails with `no such table`.
4. **Network, LLM & PII Safety:** Enforce `follow_redirects=False` and host/IP allowlists on outbound calls, keep Gemini HTTP timeout at `7000ms`, sanitize external text with `bleach` + XML boundaries, and redact PII in all logs/telemetry.
5. **Code Comments:** Write all code comments in professional English.

---

## 🚀 TIER 1.1: V1 Must-Have Quick Wins (Onboarding, Conversion & Meta Cost)

### Prompt 15 — [V1.1] Meta Embedded Signup & WhatsApp Business App Coexistence
**Branch:** `feat/meta-embedded-signup-coexistence`  
**Target:** `src/modules/integrations/adapters/meta_oauth.py`, `src/modules/integrations/webhooks/whatsapp.py`, `frontend/app/dashboard/settings/whatsapp/page.tsx`

```markdown
Implement self-serve Meta Embedded Signup with WhatsApp Business App Coexistence (דו-קיום עם אפליקציית הנייד) while obeying all Global Guardrails:

1. **OAuth Exchange & WABA Provisioning (`meta_oauth.py`):**
   - Add `POST /api/v1/integrations/meta/embedded-signup` accepting the short-lived Facebook Login authorization code + `waba_id` + `phone_number_id` from the Next.js popup.
   - Exchange the code for a System User access token via Graph API (`follow_redirects=False`, strict `graph.facebook.com` allowlist), encrypt and store it per tenant, subscribe the WABA to the app webhook, and register the phone number in `phone_numbers` (normalized E.164).
2. **Coexistence Echo & Two-Way Sync (`whatsapp.py`):**
   - Handle Meta `smb_message_echoes` / human-sent echo webhooks so messages sent by the business owner directly from their mobile WhatsApp Business app are recorded in `messages` (`sender_type="human"`) and automatically pause bot replies (`bot_active=False` or cooldown window) without triggering duplicate AI responses.
3. **Frontend Popup Flow (`frontend/app/dashboard/settings/whatsapp/page.tsx`):**
   - Add a 1-click "Connect WhatsApp Business" button launching the Meta Embedded Signup SDK popup and displaying live connection status.
4. **Tests:** Add unit tests covering token exchange SSRF protection, encrypted storage, E.164 registration, and Coexistence echo handling (ensuring human mobile replies pause the bot and do not re-trigger Gemini).

Verify with:
ruff check src tests && ruff format --check src tests
DATABASE_URL="sqlite+aiosqlite:///:memory:" STORAGE_DIR=/tmp/leadflow-storage PATH="$PWD/venv/bin:$PATH" ./scripts/verify_harness.sh
```

---

### Prompt 16 — [V1.1] Interactive WhatsApp Flows, Quick Replies & List Menus (`WF #11`)
**Branch:** `feat/whatsapp-flows-interactive`  
**Target:** `src/modules/integrations/adapters/whatsapp.py`, `src/modules/fast_response/whatsapp_pipeline.py`, `src/modules/active_closing/lead_warming_service.py`

```markdown
Upgrade plain-text WhatsApp qualification and booking to native interactive WhatsApp Flows, Quick Reply buttons, and List Menus while obeying all Global Guardrails:

1. **Interactive Message Builders (`whatsapp.py`):**
   - Add `send_interactive_buttons` (up to 3 Quick Reply buttons), `send_interactive_list` (menu sections), and `send_whatsapp_flow` (in-app multi-screen form) to `whatsapp_adapter`.
   - Respect Meta's 24h service window: use approved interactive templates outside 24h and native interactive messages inside 24h.
2. **Flow Response Ingestion (`whatsapp_pipeline.py`):**
   - Parse inbound `type == "interactive"` payloads (`button_reply`, `list_reply`, and `nfm_reply` JSON from WhatsApp Flows), sanitize fields with `bleach`, and map structured answers directly onto `Lead` qualification fields and `Appointment` slot selection in a single turn.
3. **Micro-Diagnosis & In-Chat Booking Upgrade (`lead_warming_service.py`):**
   - Replace multi-turn plain-text slot selection with Quick Reply buttons (e.g., Slot 1 / Slot 2 / Other Time) and support launching a qualification Flow in 1 billable message.
4. **Tests:** Add tests verifying interactive payload serialization, `nfm_reply` Flow JSON parsing + sanitization, and single-turn appointment booking from button clicks.

Verify with:
ruff check src tests && ruff format --check src tests
DATABASE_URL="sqlite+aiosqlite:///:memory:" STORAGE_DIR=/tmp/leadflow-storage PATH="$PWD/venv/bin:$PATH" ./scripts/verify_harness.sh
```

---

### Prompt 17 — [V1.1] Missed-Call WhatsApp-Back (`telephony.py`)
**Branch:** `feat/missed-call-whatsapp-back`  
**Target:** `src/modules/integrations/webhooks/telephony.py`, `src/modules/active_closing/telephony_tasks.py`, `tests/test_call_copilot.py`

```markdown
Implement automatic Missed-Call WhatsApp-Back (מענה אוטומטי לשיחה שלא נענתה) while obeying all Global Guardrails:

1. **Call Status Webhook Handler (`telephony.py`):**
   - Extend `src/modules/integrations/webhooks/telephony.py` with `POST /api/v1/webhooks/telephony/call-status` (fail-closed `X-Twilio-Signature` verification, `403` on invalid/missing signature).
   - Detect unanswered inbound calls (`CallStatus` in `{"no-answer", "busy", "canceled"}`), normalize caller phone to strict E.164 (`normalize_e164`), and deduplicate by `CallSid` in Redis (`SET NX`, 24h TTL).
2. **Instant WhatsApp Recovery (`telephony_tasks.py`):**
   - Upsert the `Lead` under the matched tenant (`SET LOCAL app.current_tenant_id`) with source `TELEPHONY`, and enqueue a high-priority `realtime_chat` task dispatching the tenant's missed-call Utility Template / diagnostic opener via WhatsApp within seconds.
3. **Tests:** Add tests in `tests/test_call_copilot.py` verifying signature rejection (`403`), E.164 normalization, `CallSid` idempotency, and automatic WhatsApp dispatch only on unanswered statuses (not on `completed` calls).

Verify with:
ruff check src tests && ruff format --check src tests
DATABASE_URL="sqlite+aiosqlite:///:memory:" STORAGE_DIR=/tmp/leadflow-storage PATH="$PWD/venv/bin:$PATH" ./scripts/verify_harness.sh
```

---

## 📈 TIER 1.2: V1.2 Omnichannel, Team Operations & Retention (Months 3–6)

### Prompt 18 — [V1.2] Omnichannel Capture (IG/FB DMs) & Meta Conversions API (CAPI)
**Branch:** `feat/omnichannel-ig-fb-capi`  
**Target:** `src/modules/integrations/webhooks/facebook.py`, `src/modules/integrations/adapters/meta_capi.py`, `src/core/database/models.py`

```markdown
Add Instagram/Facebook DM ingestion and Meta Conversions API (CAPI) feedback loop while obeying all Global Guardrails:

1. **Instagram & Messenger DM Ingestion (`facebook.py`):**
   - Extend the signed Meta webhook (`X-Hub-Signature-256`) to ingest Instagram DM (`object == "instagram"`) and Messenger (`object == "page"`) messages and Click-to-WhatsApp referral metadata (`ctwa_clid`), routing them into the unified `AgentHarness` + RAG pipeline.
2. **Meta CAPI Conversion Feedback (`meta_capi.py`):**
   - Create an SSRF-safe Meta CAPI adapter (`graph.facebook.com` allowlist, `follow_redirects=False`) that hashes PII (SHA-256 normalized phone/email) and sends `Lead` / `Schedule` / `Purchase` conversion events back to the tenant's Meta Pixel / Dataset when a lead qualifies or books an appointment.
3. **Tests:** Add tests verifying HMAC signature enforcement, PII SHA-256 hashing before CAPI dispatch, and Click-to-WhatsApp `ctwa_clid` persistence.

Verify with:
ruff check src tests && ruff format --check src tests
DATABASE_URL="sqlite+aiosqlite:///:memory:" STORAGE_DIR=/tmp/leadflow-storage PATH="$PWD/venv/bin:$PATH" ./scripts/verify_harness.sh
```

---

### Prompt 19 — [V1.2] Team Shared Inbox, Round-Robin Routing & SLA Enforcement
**Branch:** `feat/team-inbox-routing-sla`  
**Target:** `src/core/database/models.py`, `alembic/versions/`, `src/modules/fast_response/leads_router.py`, `src/modules/active_closing/followup_tasks.py`

```markdown
Upgrade single-owner lead management to a multi-rep Team Shared Inbox with Round-Robin routing and SLA alerts while obeying all Global Guardrails:

1. **Schema & `FORCE RLS` Migration:**
   - Add `team_members` (scoped by `tenant_id`), `assigned_agent_id` on `leads`, `sla_target_minutes` on `business_profiles`, and `internal_notes` table (private team comments never sent to leads), all protected by PostgreSQL `FORCE ROW LEVEL SECURITY`.
2. **Round-Robin Auto-Assignment (`leads_router.py`):**
   - Implement atomic Redis-backed Round-Robin assignment for inbound leads across active team members of the tenant.
3. **SLA Breach Watchdog (`followup_tasks.py`):**
   - Add a Celery Beat check alerting the tenant manager (with Redis `SET NX` cooldown) when a lead requiring human takeover exceeds `sla_target_minutes` without a human reply.
4. **Tests:** Verify cross-tenant RLS isolation on `team_members` and `internal_notes`, fair Round-Robin distribution, and SLA breach alert deduplication.

Verify with:
ruff check src tests && ruff format --check src tests
venv/bin/alembic check
DATABASE_URL="sqlite+aiosqlite:///:memory:" STORAGE_DIR=/tmp/leadflow-storage PATH="$PWD/venv/bin:$PATH" ./scripts/verify_harness.sh
```

---

### Prompt 20 — [V1.2] Segmented WhatsApp Broadcasts & Automated Google Reviews
**Branch:** `feat/broadcasts-and-google-reviews`  
**Target:** `src/modules/fast_response/broadcast_service.py`, `src/modules/active_closing/followup_tasks.py`, `src/modules/fast_response/leads_router.py`

```markdown
Implement segmented WhatsApp template broadcasts (שידורי תפוצה מפולחים) and automated Google Business review requests while obeying all Global Guardrails:

1. **Segmented Broadcast Engine (`broadcast_service.py`):**
   - Allow tenants to filter dormant leads by status/tag and schedule approved Meta Utility/Marketing template broadcasts via Celery (`mutations` queue) with rate-limiting, pre-send estimated Meta cost calculation, and delivery/read tracking without polluting active HITL queues.
2. **Automated Google Review Request (`followup_tasks.py`):**
   - Add `google_review_url` to `business_profiles` (validated HTTPS URL) and trigger a delayed WhatsApp review-request template 2 hours after an `Appointment` is marked `COMPLETED` (deduplicated per lead).
3. **Tests:** Add tests verifying tenant isolation in audience segmentation, rate-limited broadcast dispatch, and single-send Google review deduplication.

Verify with:
ruff check src tests && ruff format --check src tests
venv/bin/alembic check
DATABASE_URL="sqlite+aiosqlite:///:memory:" STORAGE_DIR=/tmp/leadflow-storage PATH="$PWD/venv/bin:$PATH" ./scripts/verify_harness.sh
```

---

## 🔭 TIER 2: Optimization Cycle #3 & V2 Active Deal Closer (Post-Pilot Only)

> **Gate:** Execute Prompts 10–13 and 21–24 only after Design Partner pilot KPIs are met (`EDITED < 15%`, `thumbs_up > 85%`).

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

### Prompt 12 — [V2] Telephony Phase 2 — Real-Time Live Call Copilot, Battlecards & QA Scorecards
**Branch:** `feat/v2-live-call-copilot`  
**Target:** `src/modules/integrations/webhooks/telephony.py`, `src/modules/active_closing/call_copilot_service.py`, `frontend/app/dashboard/leads/[id]/page.tsx`

```markdown
Build Real-Time Live Call Copilot with Hebrew Battlecards, Monologue Alerts, and 100% QA Scorecards on top of `call_copilot_service.py` while obeying all Global Guardrails:

1. **Signed Media Streams WebSocket (`telephony.py`):** Add a WebSocket endpoint for Twilio/Vonage Media Streams with HMAC signature verification, Premium-tier `PLAN_ENTITLEMENTS` enforcement, and a pluggable low-latency streaming STT adapter (**Soniox** / **Gladia** for Hebrew + English code-switching).
2. **Ephemeral Redis Context Window & Monologue Detection:** Maintain a rolling 2–3 minute transcript buffer in Redis (`tenant:{id}:live_call:{call_sid}`, 15-minute max TTL, explicitly deleted on hangup), track rep vs. prospect talk-to-listen ratio, and emit a live **Monologue Alert** when the rep speaks continuously past threshold.
3. **Live Battlecards & Diagnostic Stream (SSE):** On objections or speaker pauses, invoke `call_copilot_service.py` + `pgvector` RAG to push (a) a **Live Battlecard** (objection response from tenant KB) and (b) **one sharp diagnostic follow-up question** (max 15 words) via SSE to `frontend/app/dashboard/leads/[id]/page.tsx`.
4. **100% Automated QA Scorecards:** On call completion, score the call against tenant-defined sales/compliance rubrics and store the structured scorecard on `call_analyses`.
5. **Tests:** Verify WebSocket auth rejection on invalid signature, Premium plan gate (`402`), Redis buffer cleanup on hangup, monologue alert trigger, and <=15-word diagnostic prompt output.

Verify with:
ruff check src tests && ruff format --check src tests
STORAGE_DIR=/tmp/leadflow-storage PATH="$PWD/venv/bin:$PATH" ./scripts/verify_harness.sh
```

---

### Prompt 21 — [V2] Commercial Closing — Quotes, Digital Signature, Israeli Payments & Sha'am
**Branch:** `feat/v2-commercial-closing`  
**Target:** `src/modules/active_closing/proposals_service.py`, `src/modules/integrations/adapters/billing.py`, `alembic/versions/`

```markdown
Build the V2 Commercial Closing module (הצעות מחיר, חתימה דיגיטלית, סליקה וחשבוניות שע"ם) while obeying all Global Guardrails:

1. **Schema & `FORCE RLS` Migration:**
   - Create `proposals` table (`id`, `user_id`, `lead_id`, `items_json`, `total_agorot`, `status` [`DRAFT`/`SENT`/`VIEWED`/`SIGNED`/`PAID`], `signed_at`, `signer_ip`, `viewed_at`, `invoice_allocation_number`) with PostgreSQL `FORCE ROW LEVEL SECURITY`.
2. **WhatsApp Proposal Delivery & Digital Signature:**
   - Auto-populate proposals from Lead + RAG pricing, send a signed single-use view/sign link via WhatsApp, record `VIEWED` timestamp on open, and capture digital signature certificate (IP, UTC timestamp, signer name).
3. **Israeli Payment & Sha'am Invoicing (`billing.py`):**
   - Trigger Meshulam/Grow payment link (Credit Card / Bit) immediately upon signature, and issue a Sha'am-compliant (`חשבוניות ישראל`) digital invoice via Morning/Meshulam API with PostgreSQL `UNIQUE(transaction_id)` idempotency.
4. **"Viewed But Not Signed" Behavioral Trigger:**
   - Celery Beat task detecting proposals in `VIEWED` status for >48h without signature, dispatching a polite WhatsApp follow-up and alerting the rep.
5. **Tests:** Verify RLS isolation, signature certificate immutability, payment webhook idempotency, and 48h viewed-not-signed follow-up deduplication.

Verify with:
ruff check src tests && ruff format --check src tests
venv/bin/alembic check
DATABASE_URL="sqlite+aiosqlite:///:memory:" STORAGE_DIR=/tmp/leadflow-storage PATH="$PWD/venv/bin:$PATH" ./scripts/verify_harness.sh
```

---

### Prompt 22 — [V2] Visual Deal Pipeline (Kanban), AI Deal Health & Stalled-Deal Alerts
**Branch:** `feat/v2-kanban-deal-health`  
**Target:** `src/modules/fast_response/leads_router.py`, `src/modules/active_closing/deal_health.py`, `frontend/app/dashboard/pipeline/page.tsx`

```markdown
Upgrade the lead list into a Visual Kanban Deal Pipeline with AI Deal Health scoring while obeying all Global Guardrails:

1. **Deal Value & Health Scoring (`deal_health.py`):**
   - Add `estimated_value_agorot`, `pipeline_stage`, and `deal_health_score` (0–100 + risk reason) to `leads`.
   - Compute `deal_health_score` deterministically + via AI signals (response latency drop, unresolved price objection, proposal viewed without signing) and flag stalled deals automatically.
2. **Kanban API & Drag-and-Drop UI (`leads_router.py`, `frontend/app/dashboard/pipeline/page.tsx`):**
   - Add `GET /api/v1/leads/pipeline` returning stage-grouped deals with total NIS value per stage and `PATCH /api/v1/leads/{id}/stage` with RLS enforcement.
   - Build a clean RTL Kanban board in Next.js showing deal value, health badge, and stalled-deal warning.
3. **Tests:** Verify cross-tenant RLS on stage updates, deal value aggregation, and stalled-deal risk detection.

Verify with:
ruff check src tests && ruff format --check src tests
venv/bin/alembic check
DATABASE_URL="sqlite+aiosqlite:///:memory:" STORAGE_DIR=/tmp/leadflow-storage PATH="$PWD/venv/bin:$PATH" ./scripts/verify_harness.sh
```

---

### Prompt 23 — [V2] Israeli CRM (`Fireberry`/`monday.com`), Local PBX & Zoom/Meet Sync
**Branch:** `feat/v2-israeli-crm-pbx-video`  
**Target:** `src/modules/integrations/adapters/crm_sync.py`, `src/modules/integrations/webhooks/telephony.py`

```markdown
Connect LeadFlow AI to local Israeli CRMs, cloud PBXs, and video call platforms via the Tenant-Scoped MCP Gateway while obeying all Global Guardrails:

1. **Two-Way Israeli CRM Connectors (`crm_sync.py`):**
   - Implement SSRF-safe adapters (`follow_redirects=False`, strict HTTPS allowlists) for **Fireberry** and **monday.com** supporting bidirectional lead/stage sync and 1-click post-call AI field updates.
2. **Local Israeli VoIP PBX Webhooks (`telephony.py`):**
   - Add signed post-call recording ingestion adapters for local Israeli PBXs (**Voicenter** / **Voipe**) normalized into the existing `CallCopilotService` + `-Q audio_queue` pipeline so SMBs keep their existing phone system.
3. **Zoom / Google Meet Transcript Ingestion:**
   - Add webhook/connector support for Zoom/Meet recordings feeding into `call_analyses` and cross-call `pgvector` RAG search.
4. **Tests:** Verify SSRF allowlist enforcement, HMAC/token webhook auth, and tenant-scoped CRM sync idempotency.

Verify with:
ruff check src tests && ruff format --check src tests
DATABASE_URL="sqlite+aiosqlite:///:memory:" STORAGE_DIR=/tmp/leadflow-storage PATH="$PWD/venv/bin:$PATH" ./scripts/verify_harness.sh
```

---

### Prompt 24 — [V2] Agency / White-Label Mode (Sub-Accounts & Vertical Snapshots)
**Branch:** `feat/v2-agency-whitelabel`  
**Target:** `src/core/database/models.py`, `src/routers/partners.py`, `alembic/versions/`

```markdown
Build Agency / White-Label Mode (פורטל סוכנויות) as a GTM distribution multiplier while obeying all Global Guardrails:

1. **Agency Hierarchy & `FORCE RLS`:**
   - Add `agencies` table and `agency_id` / `white_label_config` (logo, custom domain, brand color) with strict `FORCE ROW LEVEL SECURITY` ensuring an agency admin can only view/manage its own sub-accounts and sub-accounts remain strictly isolated from each other.
2. **Vertical Snapshots (`partners.py`):**
   - Allow agencies to export and clone vertical templates (RAG FAQs, WhatsApp Flows, diagnostic questions, and Battlecards for Clinics / Legal / Fitness) into new sub-accounts in 1 click.
3. **Tests:** Add adversarial RLS tests proving Agency A cannot access Agency B's sub-accounts and Sub-Account 1 cannot access Sub-Account 2.

Verify with:
ruff check src tests && ruff format --check src tests
venv/bin/alembic check
DATABASE_URL="sqlite+aiosqlite:///:memory:" STORAGE_DIR=/tmp/leadflow-storage PATH="$PWD/venv/bin:$PATH" ./scripts/verify_harness.sh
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

## 🔍 Quality & Coverage Gate (Reusable Audit Prompt)

### Prompt 14 — [QA Audit — ✅ Completed on V1 Core, Re-Run After Major Releases]
**Branch:** `test/workflow-coverage-audit`  
**Target:** `tests/`, `docs/WORKFLOW_VALIDATION_MATRIX.md`, `ROADMAP.md`

```markdown
Perform a strict quality and coverage audit of `tests/` against `docs/WORKFLOW_VALIDATION_MATRIX.md` and `ROADMAP.md` (do NOT rewrite passing tests — audit first, then add focused high-value tests for real gaps):

1. **Workflow Matrix Cross-Check:** Map every workflow in `docs/WORKFLOW_VALIDATION_MATRIX.md` and `ROADMAP.md` to concrete test functions in `tests/`. List any unverified workflows.
2. **Detect Shallow / Tautological Mocks:** Flag tests that mock away SQLAlchemy sessions or RLS checks where real DB state/constraints should be verified, or assert only `status_code == 200` without verifying DB side effects or Celery task arguments.
3. **Verify Post-Refactor Module & Celery Task Paths:** Grep `tests/` for legacy `src.tasks.` or `src.services.` strings in patches/assertions and fix any stale paths to match `src.modules.` / `src.core.`.
4. **Negative & Adversarial Coverage Check:** Confirm every new endpoint and external adapter has tests for: (a) cross-tenant RLS isolation, (b) invalid/missing signatures or auth (`401`/`403`), (c) exhausted Basic-tier taste quotas (`402`), and (d) SSRF / Indirect Prompt Injection payloads.
5. **Close Top Gaps & Verify:** Implement missing tests for the highest-risk gaps found (ensuring SQLite `:memory:` fixture compatibility) and run the full verification suite.

Verify with:
ruff check src tests && ruff format --check src tests
venv/bin/alembic check
DATABASE_URL="sqlite+aiosqlite:///:memory:" STORAGE_DIR=/tmp/leadflow-storage PATH="$PWD/venv/bin:$PATH" ./scripts/verify_harness.sh
```
