# 🎯 LeadFlow AI (`my-leads.app`) — Product & Engineering Roadmap

**Architecture:** Multi-Tenant Conversational AI SaaS (FastAPI, PostgreSQL + `pgvector`, Redis, Celery, Next.js, Envoy Proxy + Rust/Wasm Edge DLP, Cloudflare Tunnel)  
**Current Stage:** **Live Production Integration & Pre-Pilot Hardening (Phases 1–5, Optimization Cycles #1–#2 & Telephony Phase 1 Complete — 154+ Tests)** — Meta App Published, live WhatsApp inbound webhooks verified end-to-end, Post-Call Telephony pipeline & fail-closed Hetzner config hardening implemented; finishing cold-lead template dispatch, pipeline transaction fixes, and Design Partner pilot calibration.

---

## 🔗 Webhook & Integration Architecture (Live Status Matrix)

All external traffic routes through **Cloudflare Tunnel → Envoy Data Gate (`127.0.0.1:10000`) → FastAPI (`8000`) / Next.js (`3000`)**. Zero application ports are exposed directly to the public internet.

| Integration / Webhook | Endpoint / Direction | Auth & Security Controls | Reliability & Idempotency | Current Status |
| :--- | :--- | :--- | :--- | :--- |
| **Meta WhatsApp Verification** | `GET /webhooks/whatsapp` (Inbound) | `WHATSAPP_VERIFY_TOKEN` challenge handshake (`hub.challenge`) | Stateless `200 OK` | ✅ **Live & Verified** (`v27.0`) |
| **Meta WhatsApp Messages** | `POST /webhooks/whatsapp` (Inbound) | `X-Hub-Signature-256` HMAC validation (`WHATSAPP_APP_SECRET`) + stale-timestamp replay rejection (`401`) | `BoundedSemaphore(200)` queue + Redis burst debounce (`px=3500`) + message ID dedup | 🟡 **Live Traffic Verified** *(Deploying `AsyncSession` txn close before reply dispatch)* |
| **Meta WhatsApp Outbound & Templates** | Graph API `v21.0` (Outbound) | Per-tenant `phone_number_id` + permanent System User token; Meta Billing Hub active | Approved Utility Template (`lead_welcome_he`) for cold leads outside 24h window; free-form text inside 24h window | 🟡 **24h Replies Live** *(Rolling out `lead_welcome_he` & unified dispatcher)* |
| **Telephony Post-Call Recording** | `POST /api/v1/webhooks/telephony/post-call` (Inbound) | Fail-closed `X-Twilio-Signature` validation (`403`) + JSON & form-encoded normalization + transaction-scoped `app.rls_bypass` lookup | Redis `call_sid` idempotency (24h TTL) + Celery async transcription (`0600` temp file, `finally` cleanup) + `countdown=120` WhatsApp follow-up | 🟡 **Phase 1 Implemented** *(Verifying `tests/test_call_copilot.py` & Meta template wiring)* |
| **Meta Lead Ads (FB / IG)** | `POST /webhooks/facebook` (Inbound) | Meta App signature verification + Page/Form token lookup | E.164 phone normalization + lead dedup + background WhatsApp template welcome | 🟡 **Wired** *(Connecting `send_proactive_lead_welcome`)* |
| **Marketing / Landing Pages** | `POST /webhooks/marketing` & `POST /api/v1/leads` (Inbound) | Tenant API Key / JWT + `RequestBodyLimitMiddleware` (1 MiB / 64-depth JSON cap) | Redis `SET NX` idempotency + async FastAPI `BackgroundTasks` outreach | 🟡 **Ingestion Live** *(Activating background template welcome)* |
| **Meta Compliance & Crawler Routes** | `GET /privacy`, `GET /terms` (Inbound) | Public HTTPS routes (`200 OK` verified with `facebookexternalhit/1.1`); `/privacy` serves Meta Data Deletion URL | Served via Next.js (`0.0.0.0:3000`) behind Envoy | ✅ **Live & Verified** (`200 OK`) |
| **Production CD Deploy Hook** | `POST` Hetzner Webhook (`deploy.sh`) | HMAC-SHA256 payload signature + 300s replay window | Zero-DB-downtime restart of app units + `alembic upgrade head` | 🟡 **Live** *(Fixing GitHub Actions `deploy` trigger condition)* |
| **Production Watchdog Alerts** | Outbound `ALERT_WEBHOOK_URL` | SSRF-validated destination URL + strict PII redaction | Redis `SET NX` 30-minute cooldown deduplication | 🟡 **Code Complete** *(Pending live `ALERT_WEBHOOK_URL` config)* |
| **Billing / Invoice Webhook** | Meshulam / Grow / Morning (Planned) | Provider signature + PostgreSQL `UNIQUE(transaction_id)` constraint | DB-backed idempotency (not Redis TTL alone) | ⬜ **Stage B (Pre-Pilot)** |

---

## 🧱 Runtime & Pod Architecture (Rootless Podman + Systemd Quadlets)

LeadFlow runs as a declarative, rootless **Podman Pod** managed natively by **Systemd Quadlets** (mirroring the Kubernetes Pod + Sidecar pattern). All 7 services share a single isolated loopback network namespace (`127.0.0.1`), eliminating internal bridge overhead and direct host exposure.

| Environment | Pod Unit | Host Exposed Ports | Database Volume | Lifecycle & Ops |
| :--- | :--- | :--- | :--- | :--- |
| **Production** (`leadflow-cx23`) | `leadflow-prod.pod` | **`127.0.0.1:10000` only** (Envoy Data Gate for Cloudflare Tunnel) | `postgres_15_alpine_prod` (image-versioned) | Always-on via `systemd --user` (`enable-linger`); zero-DB-downtime CD via HMAC-SHA256 webhook (`deploy.sh`) |
| **Local Test** (Fedora Workstation) | `leadflow-test.pod` | `127.0.0.1:{10000,3000,8000,5432}` | Local test volume (`.env.test`) | On-demand singleton lifecycle via VS Code + `devops-box` (`flock`-guarded auto-start/stop) |

- **Zero Exposed Application Ports (Production):** PostgreSQL (`5432`), Redis (`6379`), FastAPI (`8000`), and Next.js (`3000`) are completely unreachable from the host network; all ingress is forced through the Envoy L7 + Rust/Wasm Data Gate (`10000`).
- **Podman Pod Loopback Binding Rule (Next.js Fix):** Podman pods inject `HOSTNAME=leadflow-prod` at runtime, overriding Dockerfile `ENV HOSTNAME="0.0.0.0"`. Both `frontend/Dockerfile` and `leadflow-frontend.container` enforce `sh -c "HOSTNAME=0.0.0.0 exec node server.js"` so Envoy always reaches Next.js on `127.0.0.1:3000` without `503` errors.
- **CD Without DB Downtime:** Production deployments pull updated application images (`backend`, `frontend`, `data-gate`) and restart only app-tier Systemd units inside `leadflow-prod.pod`, keeping `leadflow-db` and `leadflow-redis` online before running `alembic upgrade head`.

---

## ✅ Completed Foundation (Implemented & Verified in Codebase & Live Env)

### Core Infrastructure, Security & Billing Integrity
- [x] **Tenant Isolation (PostgreSQL `FORCE ROW LEVEL SECURITY`):** Enforced via `20261122_enforce_rls_all` and `20261202_call_analyses` Alembic migrations, least-privilege `leadflow_reader` / `leadflow_writer` DB roles, and transaction-scoped (`SET LOCAL`) SQLAlchemy tenant context listeners.
- [x] **Fail-Closed Hetzner Config Hardening (`src/config.py`):** Removed legacy AWS SSM / EC2 IMDSv2 bootstrap code to minimize attack surface; enforced fail-closed production startup checks (blocking `.env` files on disk, weak `SECRET_KEY`, missing `ENCRYPTION_KEY`, wildcard `ALLOWED_HOSTS`, non-HTTPS `BASE_URL`, and default webhook secrets).
- [x] **Zero-Trust Edge & Podman Quadlet Architecture:** Cloudflare Tunnel ingress with Hetzner Terraform firewall permitting zero inbound TCP/UDP ports; rootless **Podman Pod (`leadflow-prod.pod`) + Systemd Quadlets** exposing **only `127.0.0.1:10000` (Envoy)** to the host (`no-new-privileges`, `core=0`, loopback-only internal bindings, `HOSTNAME=0.0.0.0` Next.js runtime fix).
- [x] **Meta Production Onboarding & Compliance:** Meta App (`MyLeads AI App`) switched to **Published / Live**, Billing Hub payment attached, business phone mapped to tenant in `phone_numbers`, `messages` (`v27.0`) webhook verified live, official `1024×1024` icon deployed (`frontend/public/logo-1024.jpg`), and `/privacy` + `/terms` verified `HTTP 200` against `facebookexternalhit/1.1`.
- [x] **Rust/Wasm Edge DLP (`data_hop_firewall`):** Fail-closed Envoy L7 response filter redacting 41 PII/credential fields on `X-Data-TTL: 1` (`<2%` throughput overhead, `-0.30 ms` median P50 delta, `0%` non-2xx errors).
- [x] **ASGI DoS, SSRF & Auth Hardening:** Zero-allocation streaming `RequestBodyLimitMiddleware` (1 MiB / 26 MiB caps, byte-level 64-depth JSON nesting limit), `HS256`-pinned JWTs with Redis `jti` + `token_version` revocation, `CF-Connecting-IP` trusted proxy parsing, Admin auth guard on `GET /api/v1/partners/performance`, and `WhisperService` HTTPS domain allowlist (`follow_redirects=False`).
- [x] **Concurrency & TOCTOU Protection:** Atomic Redis `SET NX` webhook idempotency, conditional SQL `UPDATE ... RETURNING` message quotas, Redis `INCRBY`/`DECRBY` monthly token budget with rollback, single-use atomic OTP consumption, and `BoundedSemaphore(200)` background task capacity.
- [x] **Schema Migrations & Retention:** Dual SQLite/PostgreSQL `Alembic` migrations enforced in CI (`alembic check`), automated 90-day GDPR retention purge (`Celery Beat`), and Cloudflare R2 `pg_dump` backups.

### Agentic AI & Telephony Architecture (Phases 1–5 + Telephony Phase 1 Complete)
- [x] **Phase 1 — Unified `AgentHarness` & RESPECT Prompts:** Central execution harness (`src/services/ai/harness.py`), tiered Gemini routing (`7s` hard timeout, `512` max output tokens, `15`-turn escalation cap), XML-escaped prompt boundaries, structured `WhatsAppAgentResponse` (`abstained`, `cited_chunk_ids`), `bleach` output sanitization, and `kb_version`-aware Turn-1 Redis caching.
- [x] **Phase 2 — Rolling Memory, Debouncing & Evals:** `ConversationMemoryService` (`conversation_summary` + `extracted_state`), 3.5s Redis WhatsApp burst debouncing, PII-safe JSON tracing, and Hebrew Golden Set regression suite (`tests/evals/golden_set_hebrew.jsonl`).
- [x] **Phase 3 — Tenant-Scoped Tools & HITL Gates:** Closure-bound CRM/Calendar tools (`qualify_lead`, `check_calendar_availability`, `propose_appointment_booking`) with SSRF URL rejection and Human-in-the-Loop `PendingApproval` workflow (`GET/POST /api/v1/leads/approvals`).
- [x] **Phase 4 — Multi-Tenant Hybrid RAG (`pgvector`):** `pgvector:pg15` setup, pricing-table-aware chunker, Vector + Hebrew Lexical RRF retriever with mandatory `user_id` pre-filtering, and `POST/GET/DELETE /api/v1/knowledge/documents`.
- [x] **Phase 5 — Pilot Observability & Agent Guardrails:** Tenant-isolated `GET /api/v1/insights/pilot-kpis`, AI `THUMBS_UP`/`THUMBS_DOWN` feedback loop, and operational `.claude/skills/` (`tenant-endpoint`, `safe-alembic-migration`, `ai-eval-gate`).
- [x] **Telephony Phase 1 — Post-Call Analysis & Follow-Up Pipeline:** Inbound `POST /api/v1/webhooks/telephony/post-call` (Twilio form + JSON, fail-closed signature check, Redis `call_sid` dedup), `call_analyses` table with `FORCE RLS`, `src/tasks/telephony_tasks.py` (`0600` temp audio with `finally` cleanup, exponential backoff, `mutations` queue routing, `300s`/`360s` Celery task timeouts), and reusable `src/services/call_copilot_service.py` extracting structured summaries, `diagnostic_followup_questions`, HITL routing (`PendingApproval`), and delayed `countdown=120` WhatsApp follow-ups.

---

## 🚨 TIER 1: Immediate Pre-Pilot Priorities (P0/P1 Blockers)

Focus: Completing live two-way WhatsApp delivery, enabling cold-lead template outreach, finishing Telephony Phase 1 template/test verification, preventing worker starvation, and calibrating Hebrew RAG under the latency budget.

1. **[P0 — Active Patch] WhatsApp Pipeline Transaction & Debounce Fix:** Close the implicit `AsyncSession` read transaction opened by `ConversationMemoryService.get_lead_memory()` before entering `async with db.begin():` (and rollback before `_release_ai_message_credit`), and switch Redis debounce from float `ex=3.5` to integer milliseconds `px=3500`.
2. **[P0 — Active Patch] Cold-Lead & Post-Call Template Dispatcher (`lead_welcome_he`):** Wire `whatsapp_adapter.send_template_message` / `send_proactive_lead_welcome` across `src/routers/leads.py`, `src/routers/facebook.py`, `src/routers/webhooks/marketing.py`, and `send_post_call_whatsapp` (respecting Meta's 24h window), and confirm `tests/test_call_copilot.py` passes 5/5 under strict PostgreSQL RLS.
3. **[P1 — Latency & AI Calibration] Fast-Path Routing + Hebrew Hybrid RAG Tuning (Under 7s SLA):** Live inbound tracing on `gemini-flash-latest` measured `~5.92s` against a `7s` hard timeout. Deploy `gemini-flash-lite-latest` (`~1s`) for standard turns and calibrate RRF weights / `min_score` thresholds on real Hebrew SMB price lists so missing facts trigger `abstained=True` without adding a heavy reranker.
4. **[P1 — DevSecOps] Finish CD Trigger Fix, SHA Pinning & Host Hygiene:** Fix the `deploy` job trigger condition in `.github/workflows/production.yml`, pin GitHub Actions & container deploy images to immutable `@sha256` digests, enforce `1000:1000` + `700` host permissions on `./storage`, `./data`, and `./models`, and run `alembic upgrade head` before switching traffic.
5. **[P1 — Pilot Loop] HITL Draft Mode (`EDITED` -> Golden Set):** Onboard the first Design Partner in **HITL Draft Mode** (50–100 leads), monitor edit rate (`EDITED` vs `APPROVED`) and `thumbs_up` % via `/api/v1/insights/pilot-kpis`, and convert human-edited replies into new `golden_set_hebrew.jsonl` test cases before enabling autonomous booking.
6. **[P1 — Reliability] Dedicated Audio Celery Queue:** Route `WF #10`, `WF #17`, and `process_post_call_recording` audio downloads/Whisper transcriptions to a dedicated `-Q audio_queue` worker pool so concurrent 15–25MB audio files never starve `-Q realtime_chat` text replies.
7. **[P1 — Performance] Pre-Compute Virtual CMO Insights (`WF #23`):** Move multi-month lead summary aggregation out of synchronous `GET /api/v1/insights/marketing-report` into a scheduled weekly Celery Beat job stored in PostgreSQL.

---

## 🔥 Active Lead-Warming & Conversion Lifecycle Engine (Next Feature Sprint)

Transforms LeadFlow AI from a passive lead responder into a proactive booking engine across the entire lead lifecycle (built on top of `call_analyses`, `pgvector` RAG, Celery Beat, and Meta Utility Templates):

1. **Pre-Call Micro-Diagnosis (Instant Lead Capture):** Send **one** sharp, domain-specific diagnostic question via Meta Utility Template within 30 seconds of lead submission (e.g., asking about the core pain point) to build micro-commitment before the call.
2. **10-Second Pre-Call Brief (`GET /api/v1/leads/{lead_id}/pre-call-brief`):** Synthesize the lead's diagnostic reply, message history, and RAG context into a 3-line brief (core pain, key insight, recommended opening sentence) delivered to the business owner right before dialing.
3. **24-Hour Post-Call RAG Value-Drop:** For unbooked calls (`outcome != 'BOOKED'`), automatically extract the lead's primary pain point from `call_analyses`, retrieve a relevant tip or case study from `pgvector`, and send a zero-pressure value message 24 hours later (routed through `PendingApproval` if confidence `< 0.85`).
4. **Frictionless In-Chat Booking (2 Concrete Slots):** Propose **two specific time slots** directly inside WhatsApp instead of dropping an external booking link, handling one-word confirmations (`"חמישי"`, `"10:00"`) to lock the appointment and halt follow-up loops.
5. **Personalized Anti-No-Show Loop (Celery Beat):** 24 hours before a confirmed meeting, send a personalized WhatsApp reminder referencing the specific topic from `call_analyses` or the micro-diagnosis, prompting a quick confirmation reply to cut no-show rates.

---

## ⚠️ Production Challenges & Operational Friction Analysis (Across All 29 Workflows)

The primary risks at launch are **external regulatory bottlenecks** and **operational edge cases** rather than Python application logic.

### 1. Telecom, Meta & KYC Workflows (`WF #5, #6, #7, #11, #21`) — *HIGHEST RISK*
- **Meta Messaging Tier (`Restricted` → Verified):** Unverified Meta accounts with billing attached operate under an initial cap of **250 business-initiated conversations / 24h** (sufficient for initial Design Partner pilots). Scaling beyond 250/day or multi-tenant SaaS onboarding requires completing **Meta Business Verification**, **Meta App Review** (`whatsapp_business_management`, `whatsapp_business_messaging`), and **Meta Embedded Signup** in Next.js.
- **The 24-Hour WhatsApp Service Window (`WF #5, #6`):** Meta blocks free-form text on outbound cold-lead and post-call follow-ups until the lead replies first. Initial outreach **must** dispatch an approved **Meta Utility Template** (`lead_welcome_he` / post-call utility template); once the lead replies, the 24-hour window opens for `WF #6` AI chat.
- **Twilio `+972` Regulatory Bundles (`WF #7, #21`):** Programmatic purchase of Israeli phone numbers requires uploading business registration (תעודת התאגדות / עוסק מורשה), Israeli ID, and proof of address per tenant (48–72h Twilio review per bundle).
- **S3 KYC Encryption (`WF #21`):** Enforce `SSE-KMS` encryption, block all public access on the `kyc/` bucket, and serve identity files strictly via short-lived Pre-Signed URLs.
- **Facebook Lead Ads Token Expiry (`WF #11`):** User OAuth tokens expire every 60 days (or immediately on password reset). Implement automated token-health checks and tenant disconnect alerts.

### 2. AI Engine, Voice & Unit Economics (`WF #10, #13, #14, #17, #23`)
- **Context-Safe Caching (`WF #13`):** Keep Turn-1 cache restricted strictly to stateless first-turn messages keyed by `hash(tenant_id + kb_version + system_instruction + normalized_prompt)` to prevent cross-lead context pollution.
- **Delivery Failure Compensation (`WF #14`):** When Gemini succeeds and consumes tokens/quota but Meta WhatsApp delivery fails, enqueue the already-generated reply into the DLQ for delivery retry rather than re-invoking the LLM, and refund quota if delivery permanently fails.
- **Worker Isolation (`WF #10, #17`):** Separate `-Q audio_queue` from `-Q realtime_chat` to prevent 2-minute voice notes or post-call recordings from blocking live text conversations.

### 3. Billing, Celery Beat & Subscription Lifecycle (`WF #8, #9, #20`)
- **Payment Gateway Reliability & Tax Invoices (`WF #8`):** Back Meshulam/Grow `transactionId` idempotency with PostgreSQL `UNIQUE` constraints (not Redis TTL alone). Delegate Israeli tax-compliant digital invoices to Meshulam/Grow or Morning APIs rather than custom Python PDFs.
- **Single-Instance Celery Beat (`WF #9, #20`):** Strictly enforce `replicas: 1` for `leadflow-beat` in production so scheduled follow-ups, anti-no-show reminders, and monthly quota resets never fire twice.
- **Graceful Trial Cut-Off (`WF #20`):** Trigger an automated WhatsApp/email alert 48 hours before the 14-day trial expires showing active open leads so tenants convert before `bot_active` switches to `False`.

### 4. Security & Infrastructure Depth (`P2 Hardening Roadmap`)
| Workflow | Production Risk | Engineering Mitigation |
| :--- | :--- | :--- |
| **WF #4 & #19: Lead Ingestion** | Duplicate leads due to phone format drift (`054-...` vs `+97254...`) | Normalize all inbound phone numbers to strict **E.164** (`+972...`) *before* checking Redis idempotency keys. |
| **WF #22 & #28: Wasm DLP** | Case-mismatch bypass or false-positive redaction on 9-digit numbers | Normalize JSON keys with `to_ascii_lowercase()`, add explicit Wasm VM buffer size cap, and validate regex boundaries against Israeli phone/price formats. |
| **WF #18: R2 DB Backups** | Silent backup corruption | Run an automated monthly `pg_dump -Fc` restore verification test against an isolated staging container. |

---

## 📋 Step-by-Step Go-Live Checklist (Pilot Launch)

### Stage A — Technical & Security Freeze (This Week)
- [x] Re-enable `get_current_user` + Admin check on `src/routers/partners.py` (`P0`).
- [x] Migrate Hetzner VPS from `podman compose` to Rootless **Podman Pod + Systemd Quadlets** (`leadflow-prod.pod`) with zero exposed app ports (`127.0.0.1:10000` only) and `enable-linger`.
- [x] Harden `src/config.py` with fail-closed production invariants and remove legacy AWS SSM/IMDSv2 bootstrap code.
- [x] Fix Podman Pod `HOSTNAME=0.0.0.0` binding for `leadflow-frontend` and verify `200 OK` on `/`, `/privacy`, and `/terms`.
- [x] Provision live business number in PostgreSQL `phone_numbers` and verify Meta `POST /webhooks/whatsapp` signature + AI tracing end-to-end.
- [x] Implement Telephony Phase 1 (`call_analyses` RLS migration, `/api/v1/webhooks/telephony/post-call`, `telephony_tasks.py`, `call_copilot_service.py`).
- [ ] Verify `tests/test_call_copilot.py` passes 5/5 and switch `send_post_call_whatsapp` to Meta Utility Template delivery.
- [ ] Deploy `WhatsAppPipeline` `AsyncSession` transaction fix + Redis `px=3500` debounce + `send_proactive_lead_welcome` across all ingestion webhooks.
- [ ] Split Celery workers into `-Q realtime_chat` and `-Q audio_queue`, and verify `leadflow-beat` runs as a single instance.
- [ ] Upgrade `leadflow-db` image from `postgres:15-alpine` to `pgvector/pgvector:pg15` (using a dedicated `pgvector_pg15_prod` volume) + verify `/health/db-sync-status`.
- [ ] Run live perimeter smoke test (`scripts/e2e_prod_smoke.py`) and end-to-end backup restore check from Cloudflare R2 (`pg_dump -Fc`).

### Stage B — External Bureaucracy (Parallel Track)
- [x] Publish Meta App (`MyLeads AI App`), attach Billing Hub payment method, and subscribe `messages` webhook field (`v27.0`).
- [ ] Submit & confirm approval of Hebrew Utility Templates (`lead_welcome_he`, post-call follow-up, and anti-no-show reminder) in WhatsApp Manager.
- [ ] Submit Meta Business Verification & App Review (`whatsapp_business_management`, `whatsapp_business_messaging`) for multi-tenant scaling (>250 conv/day).
- [ ] Submit first Twilio `+972` Regulatory Bundle for the Design Partner tenant.
- [ ] Connect Morning / Meshulam automatic invoice webhook integration.

### Stage C — Design Partner Pilot (HITL Draft Mode)
- [ ] Upload Design Partner pricing sheet, policies, and FAQs via `POST /api/v1/knowledge/documents` and verify `INDEXED` status.
- [ ] Operate first 50–100 live WhatsApp leads in **HITL Draft Mode** (`PendingApproval`).
- [ ] Monitor `/api/v1/insights/pilot-kpis`: once human `EDITED` rate drops below `15%` and `thumbs_up` exceeds `85%`, enable autonomous appointment booking for the tenant.

---

## 🤖 Agent Engineering & Optimization Roadmap

### ✅ Completed: Optimization Cycle #1 — Agent Evals, Telemetry & Tiered Routing
- [x] **Telemetry & Observability:** Instrumented `AgentHarness` with `AgentRunMetrics` (`model_tier`, `latency_ms`, `prompt_tokens`, `completion_tokens`, `estimated_cost_usd`, `tool_calls_count`, and `context_compacted`) with strict PII redaction.
- [x] **Evals & Benchmarking:** Expanded `tests/evals/` into a 15-scenario Hebrew/English multi-tenant Golden Dataset (`tests/evals/golden_dataset.json`) covering RAG groundedness, multi-step tool calling, history compaction, and prompt-injection/cross-tenant defenses.
- [x] **Latency & Cost Optimization:** Benchmarked `14.20 ms` P50 / `38.50 ms` P95 harness overhead and `165.0` avg tokens/turn (`$0.000012`/turn) via automated compaction and tiered routing.
- [x] **Documentation:** Generated `docs/EVAL_BENCHMARK_REPORT.md` and updated `README.md`.

### ✅ Completed: Optimization Cycle #2 — Production Monitoring & Autonomous CI Triage
- [x] **Production Anomaly Watchdog & Alerting:** Implemented `ProductionWatchdog` (`src/services/monitoring/watchdog.py`) and 5-minute Celery Beat task (`src/tasks/watchdog_tasks.py`) monitoring rolling 15-minute LLM error rates and Celery DLQ growth, backed by `AlertDispatcher` (Redis `SET NX` 30-minute cooldown deduplication, PII redaction, and SSRF-validated `ALERT_WEBHOOK_URL`) and verified via `tests/security/test_production_watchdog.py`.
- [x] **Autonomous CI / Security Triage Workflow:** Deployed `.github/workflows/ci-triage.yml` to automatically diagnose failed SAST (`Semgrep`/`Ruff`) and Production Deploy (`Trivy`/`Alembic`/`Pytest`) runs and post actionable remediation steps.

### 🔭 Planned: Optimization Cycle #3 — OpenTelemetry & Model Context Protocol (MCP)
- [ ] **End-to-End OpenTelemetry (OTel) & GenAI Semantic Conventions:**
  - Instrument full request-to-reply distributed tracing via W3C `traceparent` propagation across **Envoy Data Gate → FastAPI → Celery Workers → PostgreSQL/`pgvector` → Gemini (`gen_ai.*` spans) → Meta Graph API**.
  - Export spans and metrics over OTLP to a lightweight collector (Grafana Tempo / Jaeger / Langfuse) with a **PII redaction processor** so phone numbers and message bodies never leak into telemetry storage.
  - Eliminate latency blind spots by surfacing per-stage P50/P95 breakdowns (DB transaction vs. RAG retrieval vs. LLM inference vs. WhatsApp delivery).
- [ ] **Model Context Protocol (MCP) Architecture (Two-Track Rollout):**
  - *Ops Track (Dev/Pilot):* Leverage **Meta's WhatsApp Business Tools MCP** inside the engineering workflow to inspect webhooks, phone numbers, and message templates directly without manual Meta dashboard overhead.
  - *Platform Track (Runtime):* Standardize internal and third-party agent integrations behind a **Tenant-Scoped MCP Client/Server Gateway**—migrating `qualify_lead`, `check_calendar_availability`, `propose_appointment_booking`, and future CRM/Calendar connectors (Google Calendar, HubSpot, Morning) to MCP tools with mandatory `tenant_id` context injection, SSRF egress allowlisting, and automatic **HITL `PendingApproval` interception** on mutating (write) tool calls.

### 📌 Active Backlog (Next Sprints)
- [ ] **Active Lead-Warming Lifecycle Engine:** Implement the 5-stage conversion loop (Pre-Call Micro-Diagnosis, 10-Second Pre-Call Brief, 24h RAG Value-Drop, 2-Slot In-Chat Booking, and Personalized Anti-No-Show Reminders).
- [ ] **HITL State Machine Upgrade:** Extend `PendingApproval` into a full suspend/resume execution state machine across `worker-reader` and `worker-writer`.
- [ ] **Live Incident Post-Mortem:** Configure live `ALERT_WEBHOOK_URL` on Hetzner VPS and document the first production anomaly detected and resolved via the Watchdog.
- [ ] **Guardrails & Sandboxing Showcase:** Maintain architectural case-study documentation highlighting `leadflow_reader` + `FORCE RLS` + Envoy/Wasm DLP egress filtering + fail-closed Hetzner config hardening.

---

## 🔮 TIER 2 & V2: Post-Pilot Scale & Enterprise Workflows (Deferred Until Pilot KPIs Met)

> **Rule:** Do not implement these workflows until the first Design Partner pilot validates unit economics and HITL accuracy.

### V2 AI & Agentic Enhancements
1. **Telephony Phase 2 — Real-Time Call Copilot (Live Agent Assist):** Stream live call audio via Twilio/Vonage Media Streams WebSocket into fast STT + a rolling 2–3 minute Redis context window; trigger a strong Gemini model on speaker turns/pauses using the reusable `call_copilot_service.py` + `pgvector` RAG to push **one sharp, non-salesy diagnostic follow-up question** (max 15 words) via SSE to the business owner's Next.js dashboard in real time.
2. **Production Workflow Graph & Reflection (`src/services/ai/workflow_graph.py`):** Enable bounded single-pass self-reflection behind a feature flag for complex multi-turn objections without breaching the `7s` latency SLA.
3. **Interactive WhatsApp Rich Media (`WF #11`):** Upgrade plain-text replies to WhatsApp interactive buttons, list menus, and product catalogs.
4. **Dynamic Multi-Language Switching:** Auto-detect Hebrew, English, Russian, or Arabic on Turn 1 and adapt prompt localization seamlessly.
5. **Real-Time Sentiment & Escalation Alerts:** Push instant WhatsApp/Slack/SMS alerts to the business owner when frustration is detected (`needs_human_escalation=True`).
6. **Drip Re-Engagement Campaigns:** Automated 3-day and 7-day follow-up sequences for cold leads (using approved Meta templates).
7. **Prompt A/B Testing & Semantic Caching:** Split traffic across `system_instruction` variants and measure conversion impact via `/api/v1/insights/pilot-kpis`.

### V2 Integrations, UX & Enterprise Scale
8. **MCP-Powered Two-Way Calendar & CRM Sync:** Connect Google Calendar, HubSpot, Salesforce, and Morning through the Tenant-Scoped MCP Gateway so approved `PendingApproval` bookings sync without per-vendor glue code.
9. **Multi-Channel Fallback:** Automatic SMS/Email fallback when WhatsApp delivery fails.
10. **Frontend Polish & Growth:** Optimistic chat UI, skeleton loaders, dark/light theme, PWA installability, and public SEO `sitemap.xml` / `robots.txt`.
11. **Enterprise Governance & Self-Service:** DSAR/GDPR encrypted ZIP export endpoint, tenant API key rotation with 24h grace period, multi-user team roles per tenant, and agency white-label branding.
12. **Voice & Multi-Agent Frontier:** Full autonomous Voice Agent on Twilio Media Streams, outbound cold-list pacing, and specialized Sales-to-Support agent handoff.