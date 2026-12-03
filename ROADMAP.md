# 🎯 LeadFlow AI (`my-leads.app`) — Product & Engineering Roadmap

**Architecture:** Multi-Tenant Conversational AI SaaS — **Modular Monolith** (`src/core/` + `src/modules/`), FastAPI, PostgreSQL + `pgvector`, Redis, Celery, Next.js, Envoy Proxy + Rust/Wasm Edge DLP, Cloudflare Tunnel  
**Current Stage:** **V1 Core Complete & Pilot-Ready (Phases 1–5, Optimization Cycles #1–#2, Telephony Phase 1, Active Lead-Warming, Modular Monolith, Tavily, Tiered Plan Entitlements, P2 Hardening & QA Audit Complete — 219+ Tests Passing)** — Meta App Published, live WhatsApp inbound webhooks verified, CI/CD green on `main` (SHA/digest-pinned), and competitive V1/V2 feature gaps prioritized for Design Partner pilot and Israeli SMB scale.

### Core Product Pillars
1. **Engine 1 — Speed-to-Lead (`src/modules/fast_response/`, V1 Live + Competitive Table Stakes):** Instant 24/7 automated WhatsApp response, E.164 deduplication, interactive qualification (`WhatsApp Flows`), Missed-Call WhatsApp-Back, Omnichannel capture, and accurate `pgvector` Hybrid RAG Q&A.
2. **Engine 2 — Active Deal Closer (`src/modules/active_closing/`, V1 Live → V2 Real-Time & Commercial Closing):** Proactive revenue engine — Post-Call & Live Call Copilot (Live Battlecards, Monologue/QA coaching), 5-stage Active Lead-Warming Lifecycle, Visual Deal Pipeline, Quotes + Digital Signature + Israeli Payments/Sha'am, and weekly Tavily Marketing Advisor.
3. **Engine 3 — Overflow Lead Exchange (`src/modules/lead_exchange/`, V2 Post-Pilot):** Fixed-commission network routing unanswered leads (SLA breach) to available local businesses with Double Opt-In and RLS-safe immutable handoff.

---

## 💎 Monetization & Tiered Packaging (PLG "Premium Taste" Model)

Product packaging maps directly to the Modular Monolith boundaries, allowing Basic-tier customers to experience limited monthly "tastes" of Premium features at near-zero marginal cost to drive self-serve upgrades. Transparent NIS monthly billing (`₪249` Basic / `₪590` Premium / `₪1,490` Teams & Agencies target benchmark, 14-day free trial) differentiates directly against dollar-priced, seat-gated or "Book a Demo" competitors.

| Capability / Module | Basic Tier — **Speed-to-Lead** (`fast_response`) | Premium Tier — **Active Closer** (`active_closing` + Marketing) |
| :--- | :--- | :--- |
| **Instant Lead Auto-Reply + `pgvector` Hybrid RAG** | ✅ Full Access | ✅ Full Access |
| **10-Second Pre-Call Brief** | 🎁 **Taste:** Up to 3 leads / month | ✅ Unlimited |
| **Call Copilot (Post-Call Analysis & Diagnostic Questions)** | 🎁 **Taste:** First 2 calls / month | ✅ Full Access *(+ Live Battlecards & QA Scorecards in V2)* |
| **Active Lead-Warming (Value-Drop & Anti-No-Show)** | 🔒 Locked | ✅ Full Automated Loop (Celery Beat) |
| **Marketing Advisor (Tavily Competitor & Market Research)** | 🎁 **Taste:** 1-time Onboarding teaser (1 unlocked insight, rest blurred) | ✅ Weekly Cached Market Report & Upgrade Recommendations |

- **Server-Side Enforcement (Implemented):** Central `PLAN_ENTITLEMENTS` matrix in `src/core/config/policy.py` enforced via atomic Redis Lua quota checks (`src/core/security/plan_entitlements.py`) before invoking Gemini or Tavily. Exhausted tastes return `HTTP 402` (`upgrade_required: true`, `remaining_premium_tastes: 0`).
- **Frontend Upgrade UX (Implemented):** API responses expose `remaining_premium_tastes` so Next.js displays remaining monthly tastes and routes users directly to `/dashboard/billing` upon limit exhaustion.

---

## 🔗 Webhook & Integration Architecture (Live Status Matrix)

All external traffic routes through **Cloudflare Tunnel → Envoy Data Gate (`127.0.0.1:10000`) → FastAPI (`8000`) / Next.js (`3000`)**. Zero application ports are exposed directly to the public internet.

| Integration / Webhook | Endpoint / Direction | Auth & Security Controls | Reliability & Idempotency | Current Status |
| :--- | :--- | :--- | :--- | :--- |
| **Meta WhatsApp Verification** | `GET /webhooks/whatsapp` (Inbound) | `WHATSAPP_VERIFY_TOKEN` challenge handshake (`hub.challenge`) | Stateless `200 OK` | ✅ **Live & Verified** (`v27.0`) |
| **Meta WhatsApp Messages** | `POST /webhooks/whatsapp` (Inbound) | `X-Hub-Signature-256` HMAC validation (`WHATSAPP_APP_SECRET`) + stale-timestamp replay rejection (`401`) | `BoundedSemaphore(200)` + Redis burst debounce (`px=3500`) + explicit `AsyncSession` txn boundaries + `WebhookDLQ` delivery retry | ✅ **Hardened & Verified** |
| **Meta WhatsApp Outbound & Templates** | Graph API `v21.0` (Outbound) | Per-tenant `phone_number_id` + permanent System User token; Meta Billing Hub active | Unified dispatcher: `lead_welcome_he` Utility Template outside 24h window; free-form text inside 24h window | ✅ **Code Complete** *(Pending Meta template approval in Manager)* |
| **Telephony Post-Call Recording** | `POST /api/v1/webhooks/telephony/post-call` (Inbound) | Fail-closed `X-Twilio-Signature` validation (`403`) + transaction-scoped `app.rls_bypass` lookup | Redis `call_sid` idempotency (24h TTL) + isolated `-Q audio_queue` transcription (`0600` temp file, `finally` cleanup) + 24h-window-aware WhatsApp follow-up | ✅ **Phase 1 Verified** *(RLS + template routing verified)* |
| **Tavily Search & Extract API** | `[https://api.tavily.com/](https://api.tavily.com/){search,extract}` (Outbound) | `TAVILY_API_KEY` (`SecretStr`), strict `api.tavily.com` allowlist, `follow_redirects=False`, private IP SSRF block, `bleach` + `<competitor_research>` XML boundaries | Weekly Celery Beat execution into RLS-protected `marketing_report_cache` (`timeout=8.0`, graceful `[]` fallback) + Onboarding website RAG extract | ✅ **Implemented & Verified** *(9/9 security tests passing)* |
| **Meta Lead Ads (FB / IG)** | `POST /webhooks/facebook` (Inbound) | Meta App signature verification + Page/Form token lookup | Strict canonical E.164 normalization before Redis `SET NX` dedup + `send_proactive_lead_welcome` | ✅ **Wired & Hardened** |
| **Marketing / Landing Pages** | `POST /webhooks/marketing`, `/webhooks/campaign` & `POST /api/v1/leads` | Tenant API Key / JWT + `RequestBodyLimitMiddleware` (1 MiB / 64-depth JSON cap) | Canonical E.164 normalization before Redis `SET NX` idempotency + template welcome | ✅ **Live & Hardened** |
| **Meta Compliance & Crawler Routes** | `GET /privacy`, `GET /terms` (Inbound) | Public HTTPS routes (`200 OK` verified with `facebookexternalhit/1.1`); `/privacy` serves Meta Data Deletion URL | Served via Next.js (`0.0.0.0:3000`) behind Envoy | ✅ **Live & Verified** (`200 OK`) |
| **Production CD Deploy Hook** | `POST` Hetzner Webhook (`deploy.sh`) | HMAC-SHA256 payload signature + 300s replay window; SHA/digest-pinned GitHub Actions | Zero-DB-downtime restart of app units + `alembic upgrade head` before traffic switch | ✅ **CI/CD Green on `main`** |
| **Production Watchdog & Edge SecOps** | Outbound `ALERT_WEBHOOK_URL` + `infra/secops-worker/` | SSRF-validated destination URL + strict PII redaction | Redis `SET NX` 30-minute cooldown deduplication | 🟡 **Code Complete** *(Pending live `ALERT_WEBHOOK_URL` config)* |
| **Billing / Invoice Webhook (Sha'am Ready)** | Meshulam / Grow / Morning (Planned) | Provider signature + PostgreSQL `UNIQUE(transaction_id)` constraint | DB-backed idempotency + Israeli e-invoicing (`חשבוניות ישראל` >₪5,000) | ⬜ **Stage B (Pre-Pilot / V2 Commercial)** |

---

## 🧱 Runtime & Pod Architecture (Rootless Podman + Systemd Quadlets)

LeadFlow runs as a declarative, rootless **Podman Pod** managed natively by **Systemd Quadlets** (mirroring the Kubernetes Pod + Sidecar pattern). All services share a single isolated loopback network namespace (`127.0.0.1`), eliminating internal bridge overhead and direct host exposure.

| Environment | Pod Unit | Host Exposed Ports | Database Volume | Lifecycle & Ops |
| :--- | :--- | :--- | :--- | :--- |
| **Production** (`leadflow-cx23`) | `leadflow-prod.pod` | **`127.0.0.1:10000` only** (Envoy Data Gate for Cloudflare Tunnel) | `postgres_15_alpine_prod` *(upgrading to `pgvector/pgvector:pg15`)* | Always-on via `systemd --user` (`enable-linger`); zero-DB-downtime CD via HMAC-SHA256 webhook (`deploy.sh`) |
| **Local Test** (Fedora Workstation) | `leadflow-test.pod` | `127.0.0.1:{10000,3000,8000,5432}` | Local test volume (`.env.test`) | On-demand singleton lifecycle via VS Code + `devops-box` (`flock`-guarded auto-start/stop) |

- **Modular Monolith Codebase (`src/`):** Clean domain boundaries separating shared infrastructure (`src/core/`) from isolated business modules (`src/modules/integrations/`, `src/modules/fast_response/`, `src/modules/active_closing/`, and V2 `src/modules/lead_exchange/`).
- **Worker Queue Isolation:** Separate `-Q realtime_chat`, `-Q audio_queue`, and `-Q mutations` queues prevent heavy 15–25MB audio downloads/Whisper jobs from starving live WhatsApp chat; `leadflow-beat` strictly enforces `replicas: 1`.
- **Zero Exposed Application Ports & Loopback Fix:** All ingress routes exclusively through Envoy (`127.0.0.1:10000`). Both `frontend/Dockerfile` and `leadflow-frontend.container` enforce `sh -c "HOSTNAME=0.0.0.0 exec node server.js"` to prevent Podman hostname override `503` errors.

---

## ✅ Completed Foundation (Implemented & Verified — 219+ Tests Passing)

### Core Infrastructure, Security, DevSecOps & Billing Integrity
- [x] **Modular Monolith Architecture:** Refactored `src/` into `src/core/` and domain-isolated `src/modules/` with zero API/schema regressions and verified zero stale `src.tasks.*`/`src.services.*` paths.
- [x] **Tenant Isolation (`FORCE ROW LEVEL SECURITY`):** Enforced across all tenant tables (including `call_analyses`, `appointments`, `marketing_report_cache`), least-privilege `leadflow_reader` / `leadflow_writer` DB roles, and transaction-scoped (`SET LOCAL`) SQLAlchemy listeners.
- [x] **Fail-Closed Hetzner Config & CI/CD Hardening:** Removed legacy AWS SSM/IMDSv2 & `RunReveal`; verified `TAVILY_API_KEY`; pinned all `.github/workflows/production.yml` actions to immutable commit SHAs and Postgres service to `@sha256` digest; fixed deploy trigger gate and SQLite `:memory:` test fixtures.
- [x] **Zero-Trust Edge & Rust/Wasm Edge DLP (`data_hop_firewall`):** Cloudflare Tunnel + Edge SecOps worker (`infra/secops-worker/`); Rootless Podman Pod exposing only `127.0.0.1:10000`; Envoy Rust/Wasm DLP redacting 41 PII/credential fields (`<2%` overhead), hardened with `to_ascii_lowercase()` key canonicalization, explicit **2 MiB** Wasm buffer cap, and Israeli price regex boundaries (`cargo test` passing).
- [x] **ASGI DoS, SSRF, Auth & E.164 Hardening:** Streaming `RequestBodyLimitMiddleware` (1 MiB / 26 MiB, 64-depth JSON cap), `HS256`-pinned JWTs with Redis `jti`/`token_version` revocation, canonical E.164 normalization (`normalize_e164`) prior to Redis `SET NX` idempotency across all lead webhooks, and strict `follow_redirects=False` + private IP blocking in `tavily.py` and `WhisperService`.
- [x] **Concurrency, TOCTOU & Delivery Compensation:** Atomic Redis Lua `PLAN_ENTITLEMENTS` quotas (`HTTP 402`), Redis `INCRBY`/`DECRBY` token budgeting, `AsyncSession` transaction boundary + `px=3500` integer millisecond debounce fix, `WebhookDLQ` delivery-retry compensation (preserving LLM quota on transient Meta errors), atomic `PendingApproval` (`UPDATE ... RETURNING id`), and 48h Trial Cut-Off Alert (`WF #20`).
- [x] **Comprehensive QA Workflow Coverage Audit:** Cross-checked all workflows against `docs/WORKFLOW_VALIDATION_MATRIX.md`, closed cross-tenant HITL/quota test gaps, and verified **219 passed** under SQLite/PostgreSQL harness.

### Agentic AI, Telephony Phase 1, Active Lead-Warming & Virtual CMO
- [x] **Fast-Path `AgentHarness` & Hebrew Hybrid RAG (<7s SLA):** Fast-path routing to `gemini-flash-lite-latest` (~1s) for Turn-1/FAQs (`7000ms` hard HTTP timeout, `512` max tokens), calibrated Vector + Hebrew Lexical RRF with `min_score` abstention (`abstained=True`), and **16/16 (100%)** offline Golden Dataset regression pass rate.
- [x] **Unified Meta Utility Template Dispatcher (`lead_welcome_he`):** Connected across `leads_router.py`, `facebook.py`, `marketing.py`, and 24h-window-aware `send_post_call_whatsapp`.
- [x] **Telephony Phase 1 & Active Lead-Warming (5-Stage Loop):** Post-call webhook (`X-Twilio-Signature`), `audio_queue` isolation, `call_copilot_service.py` (HITL routing on price/discount/legal topics), Pre-Call Micro-Diagnosis, 10-Second Pre-Call Brief, 24h RAG Value-Drop, In-Chat Booking, and 24h Anti-No-Show Reminders.
- [x] **Tavily Market Research & Onboarding RAG:** SSRF-safe `tavily.py` wired into weekly pre-computed Virtual CMO (`marketing_report_cache`) and Onboarding website URL extraction into `pgvector`.

---

## 🚨 TIER 1 — V1 Must-Have Competitive Gaps (Speed-to-Lead & Conversion Table Stakes)

> **Source:** Competitive feature-gap audit against **Glassix, Kommo, GoHighLevel, VoiceSpin, and Clari Copilot** in the Israeli SMB market. Focus: eliminating onboarding friction, cutting Meta per-template costs, and capturing missed calls/social DMs.

### V1.1 — Immediate Conversion & Onboarding Quick Wins (Months 1–3, High ROI)
1. **[P0 — Onboarding Friction] Meta Embedded Signup + WhatsApp Business App Coexistence:**
   - Implement OAuth **Meta Embedded Signup** flow in Next.js so SMBs connect in <15 minutes without manual Meta Developer dashboard setup.
   - Support **WhatsApp Business App Coexistence** so solo owners (68.8% of Israeli businesses) can keep replying from their mobile WhatsApp Business app in parallel with cloud AI automation (two-way sync).
2. **[P0 — Conversion & Meta Cost] Interactive WhatsApp Flows, Quick Replies & List Menus (`WF #11`):**
   - Upgrade plain-text Micro-Diagnosis and In-Chat Booking to native **WhatsApp Flows** (multi-screen in-chat forms mapping directly to Lead fields + in-app calendar booking), **Quick Reply buttons** (up to 3), and **List Menus**.
   - *Economic Impact:* Collects 4–5 qualification fields in a **single billable Meta message** instead of 5 separate exchanges, drastically reducing drop-off and Meta per-template fees.
3. **[P0 — High-ROI Lead Capture] Missed-Call WhatsApp-Back (`src/modules/integrations/webhooks/telephony.py`):**
   - Trigger an instant automated WhatsApp Utility Template / diagnostic opener within seconds whenever an inbound call to the tenant's business number goes unanswered (`CallStatus` = `no-answer` / `busy` / `canceled`), turning missed clinic/service calls into live AI conversations.
4. **[P1 — Pilot Calibration] HITL Draft Mode Loop (`EDITED` → Golden Set):**
   - Operate the first 1–3 Design Partners (target beachhead: **Private Clinics & Professional Services / Legal**) in HITL Draft Mode (50–100 leads), track `EDITED < 15%` and `thumbs_up > 85%` via `/api/v1/insights/pilot-kpis`, and feed human edits back into `golden_set_hebrew.jsonl`.

### V1.2 — Omnichannel, Team Operations & Retention (Months 3–6)
5. **[P1 — Omnichannel & Ad ROI] Instagram / Facebook DMs + Meta Conversions API (CAPI):**
   - Capture leads from Instagram DMs, Facebook Messenger, and Click-to-WhatsApp ads (unlocking Meta's **72h–7d Free Entry Point** messaging window) into the unified pipeline.
   - Report qualified leads and booked appointments back to Meta Ads Manager via **Meta CAPI** to lower tenant CPL (especially valuable for agency partners).
6. **[P1 — Multi-Rep SMBs] Team Shared Inbox, Smart Routing & SLA Enforcement:**
   - Extend single-owner `user_id` lead ownership to multi-agent workspaces (2–10 reps) with **Round-Robin / tag-based auto-assignment**, private internal notes (nested team comments), and **SLA breach alerts**.
7. **[P2 — Lead Revival & Local SEO] Segmented Broadcasts & Automated Google Reviews:**
   - Add segmented WhatsApp template **Broadcasts** (with Meta cost estimator & read/click analytics) to revive dormant leads without polluting active chat tickets.
   - Trigger automated post-service WhatsApp **Google Business Profile review requests** for local SMBs/clinics.
8. **[P2 — V1.5 Scale] Hebrew AI Voice Agent (After-Hours Receptionist):**
   - Inbound Hebrew Voice AI answering calls outside business hours, qualifying leads, and booking slots (deferred until pilot unit economics are proven; shares STT/LLM stack with V2 Live Call Copilot).

---

## ⚠️ Production Challenges & Operational Friction Analysis

### 1. Telecom, Meta & Regulatory Workflows (`WF #5, #6, #7, #11, #21`) — *HIGHEST RISK*
- **Meta Messaging Tier & Pricing:** Unverified accounts cap at **250 business-initiated conversations / 24h**; scaling requires **Meta Business Verification**, **App Review**, and **Embedded Signup**. Meta's per-delivered-template pricing makes **WhatsApp Flows** and **Click-to-WhatsApp Free Entry Points** essential for margin protection.
- **Twilio `+972` KYC & Local PBXs:** Twilio Israeli number bundles require 48–72h KYC review per tenant; integrating local Israeli PBXs (`Voicenter`, `Voipe`, `PayCall`) in V2 removes the need for SMBs to replace their phone system.
- **Israeli Sha'am E-Invoicing (`חשבוניות ישראל`):** Mandatory allocation numbers for B2B transactions over ₪5,000 create strong pull for native Morning/Meshulam invoice & payment integration.

### 2. AI Engine, Worker Isolation & Security Depth
- **Context-Safe Turn-1 Caching (`WF #13`):** Strictly keyed by `hash(tenant_id + kb_version + system_instruction + normalized_prompt)`.
- **Single-Instance Beat & Backup Integrity:** Enforce `replicas: 1` for `leadflow-beat` and run monthly `pg_dump -Fc` restore verification tests from Cloudflare R2 against an isolated staging container.

---

## 📋 Step-by-Step Go-Live Checklist (Pilot Launch)

### Stage A — Technical & Security Freeze
- [x] Modular Monolith refactor, `FORCE RLS`, fail-closed Hetzner config, Podman Quadlets (`127.0.0.1:10000` only), Next.js `HOSTNAME=0.0.0.0` fix.
- [x] `WhatsAppPipeline` `AsyncSession` txn fix + Redis `px=3500` debounce + `WebhookDLQ` delivery compensation.
- [x] Unified Meta Utility Template dispatcher (`lead_welcome_he`) across cold-lead webhooks and 24h-window-aware post-call follow-ups.
- [x] SSRF-safe `tavily.py` adapter wired into weekly cached Virtual CMO (`marketing_report_cache`) & Onboarding RAG extract.
- [x] `PLAN_ENTITLEMENTS` (Basic vs. Premium + atomic Lua taste quotas + `HTTP 402` + Next.js badge) & 48h Trial Cut-Off Alert.
- [x] Fast-path `gemini-flash-lite-latest` routing (`7000ms` SLA), Hebrew Hybrid RAG RRF tuning (`16/16` evals), and `-Q audio_queue` worker split.
- [x] P2 Hardening (canonical E.164 before idempotency, Rust/Wasm DLP `to_ascii_lowercase` + 2 MiB buffer cap, atomic HITL `RETURNING id`, SHA/digest-pinned CI/CD) & QA Coverage Audit (`219 passed`).
- [ ] Upgrade `leadflow-db` image in production from `postgres:15-alpine` to `pgvector/pgvector:pg15` (dedicated `pgvector_pg15_prod` volume) + verify `/health/db-sync-status`.
- [ ] Configure live `ALERT_WEBHOOK_URL` on Hetzner VPS and verify first `ProductionWatchdog` alert delivery.
- [ ] Run live perimeter smoke test (`scripts/e2e_prod_smoke.py`) and end-to-end backup restore check from Cloudflare R2 (`pg_dump -Fc`).

### Stage B — External Bureaucracy (Parallel Track)
- [x] Publish Meta App (`MyLeads AI App`), attach Billing Hub payment method, and subscribe `messages` webhook field (`v27.0`).
- [ ] Confirm approval of Hebrew Utility Templates (`lead_welcome_he`, post-call follow-up, anti-no-show reminder, missed-call opener) in WhatsApp Manager.
- [ ] Submit Meta Business Verification & App Review (`whatsapp_business_management`, `whatsapp_business_messaging`) + enable **Embedded Signup & Coexistence**.
- [ ] Submit first Twilio `+972` Regulatory Bundle for Design Partner tenant.
- [ ] Connect Morning / Meshulam automatic invoice & subscription webhook (Sha'am compliant).

### Stage C — Design Partner Pilot (HITL Draft Mode)
- [ ] Onboard 1–3 Design Partners (Clinics / Professional Services): ingest pricing sheet & FAQs via `POST /api/v1/knowledge/documents` or Tavily Onboarding URL extract.
- [ ] Operate first 50–100 live WhatsApp leads in **HITL Draft Mode** (`PendingApproval`).
- [ ] Gate for Autonomous Booking & V2 Investment: `EDITED < 15%`, `thumbs_up > 85%`, P95 latency `< 7s`.

---

## 🤖 Agent Engineering & Optimization Roadmap

### ✅ Completed: Optimization Cycles #1 & #2
- [x] **Cycle #1 — Evals, Telemetry & Tiered Routing:** `AgentRunMetrics` (PII-redacted), 16-scenario Hebrew/English Golden Dataset (`100%` pass), `14.20 ms` P50 harness overhead, `docs/EVAL_BENCHMARK_REPORT.md`.
- [x] **Cycle #2 — Watchdog, Edge SecOps & CI Triage:** `ProductionWatchdog` (5-min Beat task + 30-min Redis cooldown), Cloudflare Edge SecOps worker (`infra/secops-worker/`), and autonomous `.github/workflows/ci-triage.yml`.

### 🔭 Planned: Optimization Cycle #3 — OpenTelemetry & Model Context Protocol (MCP)
- [ ] **End-to-End OpenTelemetry (OTel) & GenAI Semantic Conventions:** W3C `traceparent` propagation across Envoy → FastAPI → Celery → PostgreSQL/`pgvector` → Gemini (`gen_ai.*`) → Meta with a custom **PII-redacting `SpanProcessor`** exporting to Tempo/Jaeger/Langfuse.
- [ ] **Tenant-Scoped MCP Client/Server Gateway:** Wrap internal tools (`qualify_lead`, `check_calendar_availability`, `propose_appointment_booking`) and external connectors (Google Calendar, Fireberry, monday.com, HubSpot, Morning) behind a typed MCP Gateway with mandatory server-side `tenant_id` injection, SSRF allowlisting, and automatic HITL interception on write tools.
- [ ] **Durable HITL Suspend/Resume Worker Handoff:** Extend atomic `PendingApproval` resolution into a full multi-worker suspend/resume state machine across `worker-reader` and `worker-writer`.

---

## 🔮 TIER 2 & V2: Active Deal Closer, Competitive Closing Gaps & Scale (Post-Pilot Only)

> **Rule:** Do not implement V2 features until the first Design Partner pilot validates unit economics and HITL accuracy (`EDITED < 15%`, `thumbs_up > 85%`).

### V2 Core — Closing the Revenue Loop (High-ARPU Competitive Differentiators)
1. **Commercial Closing Module — Quotes, Digital Signature, Israeli Payments & Sha'am (`HIGHEST V2 ROI`):**
   - Auto-populate quotes/contracts from Lead & RAG pricing data and deliver directly inside WhatsApp.
   - Native **digital signature certificate** (IP, timestamp, email) + immediate **Israeli payment collection (Credit Card / Bit)** via Meshulam/Grow + **Sha'am (`חשבוניות ישראל`) compliant invoicing** via Morning.
   - **Behavioral Closing Triggers:** Automated follow-up when a quote is *"Viewed but not signed within 48h"* plus instant rep notification.
2. **Telephony Phase 2 — Real-Time Live Call Copilot & Hebrew Battlecards:**
   - Stream live call audio via Twilio/Vonage/local PBX Media Streams WebSocket into low-latency Hebrew streaming STT (**Soniox** or **Gladia** for fast spoken Hebrew & English code-switching) + ephemeral 2–3 min Redis transcript buffer.
   - Surface **Live Battlecards** (objection handling pulled from `pgvector` RAG) and **one sharp diagnostic follow-up question** (≤15 words) via SSE to the Next.js dashboard in real time.
3. **Call Coaching Metrics — Monologue Alerts, Talk-to-Listen Ratio & 100% Automated QA Scorecards:**
   - Emit real-time **Monologue Alerts** when a rep speaks continuously past threshold (targeting ~40–45% talk ratio) and score 100% of recorded calls against custom tenant sales/compliance rubrics + searchable **"Winning Call Game Tapes"** library.
4. **Visual Deal Pipeline (Kanban) & AI Deal Health Scoring:**
   - Upgrade lead list/status into a drag-and-drop **Kanban Deal Pipeline** with estimated deal value (NIS), automatic stage progression by the AI agent, **AI Deal Health Score**, and **"Stalled Deal"** risk alerts.
5. **Two-Way Israeli CRM, Local VoIP PBX & Video Call Integrations (via MCP Gateway):**
   - Native two-way sync with leading Israeli SMB CRMs (**Fireberry**, **monday.com**, **Origami**, **HubSpot**) + 1-click AI CRM field updates after calls.
   - Connect local Israeli cloud PBXs (**Voicenter**, **Voipe**, **PayCall**) so SMBs keep their existing phone system without migrating to Twilio.
   - Add **Zoom / Google Meet** call ingestion & cross-call RAG search (*"What are the top 3 price objections this month?"*) for consultative/B2B sales.

### V2 Growth, Network & Enterprise Scale
6. **Agency / White-Label Mode (GTM Distribution Multiplier):**
   - Multi-client Agency portal with **Sub-Accounts**, cloneable vertical **Snapshots** (Clinics, Legal, Fitness, Real Estate), custom White-Label branding, and automated agency rebilling.
7. **Overflow Lead Exchange Network (`src/modules/lead_exchange/`):**
   - Fixed-commission referral network with SLA Watchdog (e.g., 3h unanswered breach), **Double Opt-In WhatsApp consent** from the lead, **RLS-safe immutable handoff** (creating a clean new `Lead` under the receiving tenant without mutating `user_id`), and `referral_commissions` ledger.
8. **AI & Global Scale Frontier:**
   - Bounded workflow graph self-reflection (`src/core/ai/workflow_graph.py`), dynamic multi-language switching (Hebrew/English/Russian/Arabic + Latin America/Europe WhatsApp-first expansion), real-time frustration escalation alerts, multi-channel SMS/Email fallback, prompt A/B testing, and DSAR/GDPR encrypted ZIP export + API key rotation.
