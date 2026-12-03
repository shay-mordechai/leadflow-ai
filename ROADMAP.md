# 🎯 LeadFlow AI (`my-leads.app`) — Product & Engineering Roadmap

**Architecture:** Multi-Tenant Conversational AI SaaS — **Modular Monolith** (`src/core/` + `src/modules/`), FastAPI, PostgreSQL + `pgvector`, Redis, Celery, Next.js, Envoy Proxy + Rust/Wasm Edge DLP, Cloudflare Tunnel  
**Current Stage:** **Live Production Integration & Pre-Pilot Hardening (Phases 1–5, Optimization Cycles #1–#2, Telephony Phase 1, Active Lead-Warming & Modular Monolith Refactor Complete — 173+ Tests Passing)** — Meta App Published, live WhatsApp inbound webhooks verified end-to-end, fail-closed Hetzner config, Cloudflare SecOps worker, and `TAVILY_API_KEY` deployed (RunReveal removed); finishing cold-lead/post-call Meta template dispatch, Tavily market-research/onboarding wiring, tiered plan entitlements, and Design Partner pilot calibration.

### Core Product Pillars
1. **Engine 1 — Speed-to-Lead (`src/modules/fast_response/`):** Instant automated response, lead qualification, and accurate `pgvector` RAG Q&A over WhatsApp.
2. **Engine 2 — Active Deal Closer (`src/modules/active_closing/`):** Proactive revenue engine — Post-Call & Live Call Copilot (real-time diagnostic follow-up questions), 5-stage Active Lead-Warming Lifecycle, and Tavily-powered Marketing Advisor.
3. **Engine 3 — Overflow Lead Exchange (`src/modules/lead_exchange/`, V2):** Fixed-commission network routing unanswered leads (SLA breach) to available local businesses with Double Opt-In and RLS-safe handoff.

---

## 💎 Monetization & Tiered Packaging (PLG "Premium Taste" Model)

Product packaging maps directly to the Modular Monolith boundaries, allowing Basic-tier customers to experience limited monthly "tastes" of Premium features at near-zero marginal cost to drive self-serve upgrades.

| Capability / Module | Basic Tier — **Speed-to-Lead** (`fast_response`) | Premium Tier — **Active Closer** (`active_closing` + Marketing) |
| :--- | :--- | :--- |
| **Instant Lead Auto-Reply + `pgvector` RAG** | ✅ Full Access | ✅ Full Access |
| **10-Second Pre-Call Brief** | 🎁 **Taste:** Up to 3 leads / month | ✅ Unlimited |
| **Call Copilot (Post-Call Analysis & Diagnostic Questions)** | 🎁 **Taste:** First 2 calls / month | ✅ Full Access *(+ Live Call Copilot in V2)* |
| **Active Lead-Warming (Value-Drop & Anti-No-Show)** | 🔒 Locked | ✅ Full Automated Loop (Celery Beat) |
| **Marketing Advisor (Tavily Competitor & Market Research)** | 🎁 **Taste:** 1-time Onboarding teaser (1 unlocked insight, rest blurred) | ✅ Weekly Full Market Report & Upgrade Recommendations |

- **Server-Side Enforcement:** Central `PLAN_ENTITLEMENTS` matrix in `src/core/config/policy.py` enforced via atomic Redis/SQL quota checks inside `call_copilot_service.py`, `GET /api/v1/leads/{lead_id}/pre-call-brief`, and `marketing_advisor.py`. Exhausted tastes return `HTTP 402` (`upgrade_required: true`) before invoking Gemini or Tavily.
- **Frontend Upgrade UX:** API responses expose `remaining_premium_tastes` so Next.js displays remaining monthly tastes and routes users directly to `/dashboard/billing` upon limit exhaustion.

---

## 🔗 Webhook & Integration Architecture (Live Status Matrix)

All external traffic routes through **Cloudflare Tunnel → Envoy Data Gate (`127.0.0.1:10000`) → FastAPI (`8000`) / Next.js (`3000`)**. Zero application ports are exposed directly to the public internet.

| Integration / Webhook | Endpoint / Direction | Auth & Security Controls | Reliability & Idempotency | Current Status |
| :--- | :--- | :--- | :--- | :--- |
| **Meta WhatsApp Verification** | `GET /webhooks/whatsapp` (Inbound) | `WHATSAPP_VERIFY_TOKEN` challenge handshake (`hub.challenge`) | Stateless `200 OK` | ✅ **Live & Verified** (`v27.0`) |
| **Meta WhatsApp Messages** | `POST /webhooks/whatsapp` (Inbound) | `X-Hub-Signature-256` HMAC validation (`WHATSAPP_APP_SECRET`) + stale-timestamp replay rejection (`401`) | `BoundedSemaphore(200)` queue + Redis burst debounce (`px=3500`) + message ID dedup | 🟡 **Live Traffic Verified** *(Deploying `AsyncSession` txn close before reply dispatch)* |
| **Meta WhatsApp Outbound & Templates** | Graph API `v21.0` (Outbound) | Per-tenant `phone_number_id` + permanent System User token; Meta Billing Hub active | Approved Utility Template (`lead_welcome_he`) for cold leads outside 24h window; free-form text inside 24h window | 🟡 **24h Replies Live** *(Rolling out `lead_welcome_he` & unified dispatcher)* |
| **Telephony Post-Call Recording** | `POST /api/v1/webhooks/telephony/post-call` (Inbound) | Fail-closed `X-Twilio-Signature` validation (`403`) + JSON & form-encoded normalization + transaction-scoped `app.rls_bypass` lookup | Redis `call_sid` idempotency (24h TTL) + Celery async transcription (`0600` temp file, `finally` cleanup) + `countdown=120` WhatsApp follow-up | ✅ **Phase 1 Verified** *(5/5 RLS tests passing; finalizing Meta template wiring)* |
| **Tavily Search & Extract API** | `https://api.tavily.com/{search,extract}` (Outbound) | `TAVILY_API_KEY` (`SecretStr`), strict `api.tavily.com` HTTPS host allowlist, `follow_redirects=False`, `bleach` sanitization + `<competitor_research>` XML prompt boundaries | Background Celery execution only (`timeout=8.0`), graceful `[]` fallback; restricted to Onboarding & weekly Marketing Advisor (never per-lead) | 🟡 **Key Active in Prod** *(Wiring `tavily.py` into `marketing_advisor.py` & Onboarding)* |
| **Meta Lead Ads (FB / IG)** | `POST /webhooks/facebook` (Inbound) | Meta App signature verification + Page/Form token lookup | E.164 phone normalization + lead dedup + background WhatsApp template welcome | 🟡 **Wired** *(Connecting `send_proactive_lead_welcome`)* |
| **Marketing / Landing Pages** | `POST /webhooks/marketing` & `POST /api/v1/leads` (Inbound) | Tenant API Key / JWT + `RequestBodyLimitMiddleware` (1 MiB / 64-depth JSON cap) | Redis `SET NX` idempotency + async FastAPI `BackgroundTasks` outreach | 🟡 **Ingestion Live** *(Activating background template welcome)* |
| **Meta Compliance & Crawler Routes** | `GET /privacy`, `GET /terms` (Inbound) | Public HTTPS routes (`200 OK` verified with `facebookexternalhit/1.1`); `/privacy` serves Meta Data Deletion URL | Served via Next.js (`0.0.0.0:3000`) behind Envoy | ✅ **Live & Verified** (`200 OK`) |
| **Production CD Deploy Hook** | `POST` Hetzner Webhook (`deploy.sh`) | HMAC-SHA256 payload signature + 300s replay window | Zero-DB-downtime restart of app units + `alembic upgrade head` | 🟡 **Live** *(Fixing GitHub Actions `deploy` trigger condition)* |
| **Production Watchdog & Edge SecOps** | Outbound `ALERT_WEBHOOK_URL` + `infra/secops-worker/` | SSRF-validated destination URL + strict PII redaction | Redis `SET NX` 30-minute cooldown deduplication | 🟡 **Code Complete** *(Pending live `ALERT_WEBHOOK_URL` config)* |
| **Billing / Invoice Webhook** | Meshulam / Grow / Morning (Planned) | Provider signature + PostgreSQL `UNIQUE(transaction_id)` constraint | DB-backed idempotency (not Redis TTL alone) | ⬜ **Stage B (Pre-Pilot)** |

---

## 🧱 Runtime & Pod Architecture (Rootless Podman + Systemd Quadlets)

LeadFlow runs as a declarative, rootless **Podman Pod** managed natively by **Systemd Quadlets** (mirroring the Kubernetes Pod + Sidecar pattern). All 7 services share a single isolated loopback network namespace (`127.0.0.1`), eliminating internal bridge overhead and direct host exposure.

| Environment | Pod Unit | Host Exposed Ports | Database Volume | Lifecycle & Ops |
| :--- | :--- | :--- | :--- | :--- |
| **Production** (`leadflow-cx23`) | `leadflow-prod.pod` | **`127.0.0.1:10000` only** (Envoy Data Gate for Cloudflare Tunnel) | `postgres_15_alpine_prod` (image-versioned) | Always-on via `systemd --user` (`enable-linger`); zero-DB-downtime CD via HMAC-SHA256 webhook (`deploy.sh`) |
| **Local Test** (Fedora Workstation) | `leadflow-test.pod` | `127.0.0.1:{10000,3000,8000,5432}` | Local test volume (`.env.test`) | On-demand singleton lifecycle via VS Code + `devops-box` (`flock`-guarded auto-start/stop) |

- **Modular Monolith Codebase (`src/`):** Clean domain boundaries separating shared infrastructure (`src/core/` — config, database, security, AI, monitoring) from isolated business modules (`src/modules/integrations/`, `src/modules/fast_response/`, `src/modules/active_closing/`, and V2 `src/modules/lead_exchange/`), keeping `src/main.py` and `src/worker.py` as stable runtime entrypoints.
- **Zero Exposed Application Ports (Production):** PostgreSQL (`5432`), Redis (`6379`), FastAPI (`8000`), and Next.js (`3000`) are completely unreachable from the host network; all ingress is forced through the Envoy L7 + Rust/Wasm Data Gate (`10000`).
- **Podman Pod Loopback Binding Rule (Next.js Fix):** Podman pods inject `HOSTNAME=leadflow-prod` at runtime, overriding Dockerfile `ENV HOSTNAME="0.0.0.0"`. Both `frontend/Dockerfile` and `leadflow-frontend.container` enforce `sh -c "HOSTNAME=0.0.0.0 exec node server.js"` so Envoy always reaches Next.js on `127.0.0.1:3000` without `503` errors.
- **CD Without DB Downtime:** Production deployments pull updated application images (`backend`, `frontend`, `data-gate`) and restart only app-tier Systemd units inside `leadflow-prod.pod`, keeping `leadflow-db` and `leadflow-redis` online before running `alembic upgrade head`.

---

## ✅ Completed Foundation (Implemented & Verified in Codebase & Live Env)

### Core Infrastructure, Security & Billing Integrity
- [x] **Modular Monolith Architecture:** Refactored `src/` into `src/core/` and domain-isolated `src/modules/` (`integrations`, `fast_response`, `active_closing`, `lead_exchange`) with zero API/schema regressions.
- [x] **Tenant Isolation (PostgreSQL `FORCE ROW LEVEL SECURITY`):** Enforced via `20261122_enforce_rls_all`, `20261202_call_analyses`, and `20261203_lead_warming_lifecycle` Alembic migrations, least-privilege `leadflow_reader` / `leadflow_writer` DB roles, and transaction-scoped (`SET LOCAL`) SQLAlchemy tenant context listeners.
- [x] **Fail-Closed Hetzner Config Hardening (`src/core/config.py`):** Removed legacy AWS SSM / EC2 IMDSv2 bootstrap code and deprecated `RunReveal` telemetry config; provisioned `TAVILY_API_KEY` in `.env.production` (verified active in production containers); enforced fail-closed startup checks (blocking `.env` files inside containers, weak `SECRET_KEY`, missing `ENCRYPTION_KEY`, wildcard `ALLOWED_HOSTS`, non-HTTPS `BASE_URL`, and default webhook secrets).
- [x] **Zero-Trust Edge, SecOps Worker & Podman Quadlets:** Cloudflare Tunnel ingress with Hetzner Terraform firewall permitting zero inbound TCP/UDP ports; Cloudflare Edge SecOps worker (`infra/secops-worker/`); rootless **Podman Pod (`leadflow-prod.pod`) + Systemd Quadlets** exposing **only `127.0.0.1:10000` (Envoy)** to the host (`no-new-privileges`, `core=0`, loopback-only internal bindings, `HOSTNAME=0.0.0.0` Next.js runtime fix).
- [x] **Meta Production Onboarding & Compliance:** Meta App (`MyLeads AI App`) switched to **Published / Live**, Billing Hub payment attached, business phone mapped to tenant in `phone_numbers`, `messages` (`v27.0`) webhook verified live, official `1024×1024` icon deployed (`frontend/public/logo-1024.jpg`), and `/privacy` + `/terms` verified `HTTP 200` against `facebookexternalhit/1.1`.
- [x] **Rust/Wasm Edge DLP (`data_hop_firewall`):** Fail-closed Envoy L7 response filter redacting 41 PII/credential fields on `X-Data-TTL: 1` (`<2%` throughput overhead, `-0.30 ms` median P50 delta, `0%` non-2xx errors).
- [x] **ASGI DoS, SSRF & Auth Hardening:** Zero-allocation streaming `RequestBodyLimitMiddleware` (1 MiB / 26 MiB caps, byte-level 64-depth JSON nesting limit), `HS256`-pinned JWTs with Redis `jti` + `token_version` revocation, `CF-Connecting-IP` trusted proxy parsing, Admin auth guard on `GET /api/v1/partners/performance`, and `WhisperService` HTTPS domain allowlist (`follow_redirects=False`).
- [x] **Concurrency & TOCTOU Protection:** Atomic Redis `SET NX` webhook idempotency, conditional SQL `UPDATE ... RETURNING` message quotas, Redis `INCRBY`/`DECRBY` monthly token budget with rollback, single-use atomic OTP consumption, and `BoundedSemaphore(200)` background task capacity.
- [x] **Schema Migrations & Retention:** Dual SQLite/PostgreSQL `Alembic` migrations enforced in CI (`alembic check`), automated 90-day GDPR retention purge (`Celery Beat`), and Cloudflare R2 `pg_dump` backups.

### Agentic AI, Telephony & Active Closing Architecture (Phases 1–5 + Telephony Phase 1 + Lead-Warming Complete)
- [x] **Phase 1 — Unified `AgentHarness` & RESPECT Prompts:** Central execution harness (`src/core/ai/harness.py`), tiered Gemini routing (`7s` hard timeout, `512` max output tokens, `15`-turn escalation cap), XML-escaped prompt boundaries, structured `WhatsAppAgentResponse` (`abstained`, `cited_chunk_ids`), `bleach` output sanitization, and `kb_version`-aware Turn-1 Redis caching.
- [x] **Phase 2 — Rolling Memory, Debouncing & Evals:** `ConversationMemoryService` (`conversation_summary` + `extracted_state`), 3.5s Redis WhatsApp burst debouncing, PII-safe JSON tracing, and Hebrew Golden Set regression suite (`tests/evals/golden_set_hebrew.jsonl`).
- [x] **Phase 3 — Tenant-Scoped Tools & HITL Gates:** Closure-bound CRM/Calendar tools (`qualify_lead`, `check_calendar_availability`, `propose_appointment_booking`) with SSRF URL rejection and Human-in-the-Loop `PendingApproval` workflow (`GET/POST /api/v1/leads/approvals`).
- [x] **Phase 4 — Multi-Tenant Hybrid RAG (`pgvector`):** `pgvector:pg15` setup, pricing-table-aware chunker, Vector + Hebrew Lexical RRF retriever with mandatory `user_id` pre-filtering, and `POST/GET/DELETE /api/v1/knowledge/documents`.
- [x] **Phase 5 — Pilot Observability & Agent Guardrails:** Tenant-isolated `GET /api/v1/insights/pilot-kpis`, AI `THUMBS_UP`/`THUMBS_DOWN` feedback loop, and operational `.claude/skills/` (`tenant-endpoint`, `safe-alembic-migration`, `ai-eval-gate`).
- [x] **Telephony Phase 1 — Post-Call Analysis & Follow-Up Pipeline (`5/5` RLS Tests Passing):** Inbound `POST /api/v1/webhooks/telephony/post-call` (`src/modules/integrations/webhooks/telephony.py`), `call_analyses` table with `FORCE RLS`, `src/modules/active_closing/telephony_tasks.py` (`0600` temp audio with `finally` cleanup, exponential backoff, `mutations` queue routing), and reusable `src/modules/active_closing/call_copilot_service.py` extracting structured summaries, `diagnostic_followup_questions`, HITL routing (`PendingApproval`), and delayed `countdown=120` WhatsApp follow-ups (`tests/test_call_copilot.py`).
- [x] **Active Lead-Warming & Conversion Lifecycle Engine (`5/5` RLS Tests Passing):** Implemented in `src/modules/active_closing/lead_warming_service.py`, `followup_tasks.py`, and `20261203_lead_warming_lifecycle.py` (`tests/test_lead_warming_lifecycle.py`):
  1. *Pre-Call Micro-Diagnosis:* Instant sharp diagnostic question on lead capture.
  2. *10-Second Pre-Call Brief:* `GET /api/v1/leads/{lead_id}/pre-call-brief` synthesizing diagnostic reply + RAG into core pain, insight, and opening sentence.
  3. *24-Hour Post-Call RAG Value-Drop:* Extracts primary pain point from `call_analyses`, retrieves a `pgvector` tip/case study, and sends zero-pressure value (or routes to HITL `PendingApproval` for sensitive topics/low confidence).
  4. *Frictionless In-Chat Booking:* Proposes 2 concrete time slots in WhatsApp and parses short slot confirmations to lock appointments.
  5. *Personalized Anti-No-Show Reminders:* Celery Beat task sending 24h pre-meeting reminders referencing the lead's specific pain point.

---

## 🚨 TIER 1: Immediate Pre-Pilot Priorities (P0/P1 Blockers)

Focus: Completing live two-way WhatsApp delivery, enabling cold-lead & post-call Meta template outreach, wiring Tavily into Market Research & Onboarding, enforcing Basic/Premium plan entitlements, preventing worker starvation, and calibrating Hebrew RAG under the latency budget.

1. **[P0 — Active Patch] WhatsApp Pipeline Transaction & Debounce Fix:** Close the implicit `AsyncSession` read transaction opened by `ConversationMemoryService.get_lead_memory()` before entering `async with db.begin():` (and rollback before `_release_ai_message_credit`), and switch Redis debounce from float `ex=3.5` to integer milliseconds `px=3500`.
2. **[P0 — Active Patch] Cold-Lead & Post-Call Template Dispatcher (`lead_welcome_he`):** Wire `whatsapp_adapter.send_template_message` / `send_proactive_lead_welcome` across `src/modules/fast_response/leads_router.py`, `src/modules/integrations/webhooks/facebook.py`, `src/modules/integrations/webhooks/marketing.py`, and `send_post_call_whatsapp` (respecting Meta's 24h window).
3. **[P1 — Market Research & Onboarding] Tavily API Adapter (`tavily.py`):** Build SSRF-safe `src/modules/integrations/adapters/tavily.py` (`search_market_research` + `extract_website_content`, `follow_redirects=False`, `bleach` + `<competitor_research>` XML prompt boundaries) and wire into `src/modules/fast_response/marketing_advisor.py` (weekly background competitor benchmarking) and tenant Onboarding (auto-extracting business websites into `pgvector` RAG). *Strictly excluded from per-lead enrichment to preserve credit economics.*
4. **[P1 — Monetization] Tiered Plan Entitlements & "Premium Taste" Gates:** Implement `PLAN_ENTITLEMENTS` in `src/core/config/policy.py` separating **Basic (Speed-to-Lead)** from **Premium (Active Closer + Marketing Advisor)** with atomic monthly taste quotas (3 Pre-Call Briefs, 2 Call Copilot analyses, 1 Onboarding Marketing teaser) enforced server-side (`HTTP 402` / `remaining_premium_tastes`).
5. **[P1 — Latency & AI Calibration] Fast-Path Routing + Hebrew Hybrid RAG Tuning (Under 7s SLA):** Live inbound tracing on `gemini-flash-latest` measured `~5.92s` against a `7s` hard timeout. Deploy `gemini-flash-lite-latest` (`~1s`) for standard turns and calibrate RRF weights / `min_score` thresholds on real Hebrew SMB price lists so missing facts trigger `abstained=True` without adding a heavy reranker.
6. **[P1 — DevSecOps] Finish CD Trigger Fix, SHA Pinning & Host Hygiene:** Fix the `deploy` job trigger condition in `.github/workflows/production.yml`, pin GitHub Actions & container deploy images to immutable `@sha256` digests, enforce `1000:1000` + `700` host permissions on `./storage`, `./data`, and `./models`, and run `alembic upgrade head` before switching traffic.
7. **[P1 — Pilot Loop] HITL Draft Mode (`EDITED` -> Golden Set):** Onboard the first Design Partner in **HITL Draft Mode** (50–100 leads), monitor edit rate (`EDITED` vs `APPROVED`) and `thumbs_up` % via `/api/v1/insights/pilot-kpis`, and convert human-edited replies into new `golden_set_hebrew.jsonl` test cases before enabling autonomous booking.
8. **[P1 — Reliability] Dedicated Audio Celery Queue:** Route `WF #10`, `WF #17`, and `process_post_call_recording` audio downloads/Whisper transcriptions to a dedicated `-Q audio_queue` worker pool so concurrent 15–25MB audio files never starve `-Q realtime_chat` text replies.
9. **[P1 — Performance] Pre-Compute Virtual CMO Insights (`WF #23`):** Move multi-month lead summary aggregation + Tavily competitor scans out of synchronous `GET /api/v1/insights/marketing-report` into a scheduled weekly Celery Beat job stored in PostgreSQL.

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
- **Tavily Credit & Indirect Prompt Injection Controls (`WF #23`):** Restrict Tavily calls strictly to one-time Onboarding extraction and weekly background Marketing Advisor jobs (never per end-lead) to keep monthly credit burn predictable, and sanitize/XML-isolate all external web snippets before passing them to Gemini.

### 3. Billing, Celery Beat & Subscription Lifecycle (`WF #8, #9, #20`)
- **Payment Gateway Reliability & Tax Invoices (`WF #8`):** Back Meshulam/Grow `transactionId` idempotency with PostgreSQL `UNIQUE` constraints (not Redis TTL alone). Delegate Israeli tax-compliant digital invoices to Meshulam/Grow or Morning APIs rather than custom Python PDFs.
- **Single-Instance Celery Beat (`WF #9, #20`):** Strictly enforce `replicas: 1` for `leadflow-beat` in production so scheduled follow-ups, anti-no-show reminders, weekly market reports, and monthly quota resets never fire twice.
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
- [x] Harden `src/core/config.py` with fail-closed production invariants and remove legacy AWS SSM/IMDSv2 bootstrap code.
- [x] Remove deprecated `RunReveal` config and inject/verify `TAVILY_API_KEY` in production `.env.production` & Quadlet containers.
- [x] Fix Podman Pod `HOSTNAME=0.0.0.0` binding for `leadflow-frontend` and verify `200 OK` on `/`, `/privacy`, and `/terms`.
- [x] Provision live business number in PostgreSQL `phone_numbers` and verify Meta `POST /webhooks/whatsapp` signature + AI tracing end-to-end.
- [x] Implement & verify Telephony Phase 1 + Active Lead-Warming Lifecycle (`10/10` RLS tests passing across `tests/test_call_copilot.py` and `tests/test_lead_warming_lifecycle.py`).
- [x] Refactor codebase into Modular Monolith (`src/core/` + `src/modules/`).
- [ ] Implement SSRF-safe `tavily.py` adapter and connect to `marketing_advisor.py` (weekly market research) and Onboarding website extraction.
- [ ] Implement `PLAN_ENTITLEMENTS` (Basic vs. Premium + monthly "Premium Taste" quotas) in backend + Next.js upgrade prompts.
- [ ] Switch `send_post_call_whatsapp` and cold-lead ingestion webhooks to Meta Utility Template delivery (`lead_welcome_he`).
- [ ] Deploy `WhatsAppPipeline` `AsyncSession` transaction fix + Redis `px=3500` debounce.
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
- [ ] Upload Design Partner pricing sheet, policies, and FAQs via `POST /api/v1/knowledge/documents` (or Tavily Onboarding URL extract) and verify `INDEXED` status.
- [ ] Operate first 50–100 live WhatsApp leads in **HITL Draft Mode** (`PendingApproval`).
- [ ] Monitor `/api/v1/insights/pilot-kpis`: once human `EDITED` rate drops below `15%` and `thumbs_up` exceeds `85%`, enable autonomous appointment booking for the tenant.

---

## 🤖 Agent Engineering & Optimization Roadmap

### ✅ Completed: Optimization Cycle #1 — Agent Evals, Telemetry & Tiered Routing
- [x] **Telemetry & Observability:** Instrumented `AgentHarness` with `AgentRunMetrics` (`model_tier`, `latency_ms`, `prompt_tokens`, `completion_tokens`, `estimated_cost_usd`, `tool_calls_count`, and `context_compacted`) with strict PII redaction.
- [x] **Evals & Benchmarking:** Expanded `tests/evals/` into a 15-scenario Hebrew/English multi-tenant Golden Dataset (`tests/evals/golden_dataset.json`) covering RAG groundedness, multi-step tool calling, history compaction, and prompt-injection/cross-tenant defenses.
- [x] **Latency & Cost Optimization:** Benchmarked `14.20 ms` P50 / `38.50 ms` P95 harness overhead and `165.0` avg tokens/turn (`$0.000012`/turn) via automated compaction and tiered routing.
- [x] **Documentation:** Generated `docs/EVAL_BENCHMARK_REPORT.md` and updated `README.md`.

### ✅ Completed: Optimization Cycle #2 — Production Monitoring, Edge SecOps & Autonomous CI Triage
- [x] **Production Anomaly Watchdog & Edge SecOps:** Implemented `ProductionWatchdog` (`src/core/monitoring/watchdog.py`), 5-minute Celery Beat task (`src/core/monitoring/watchdog_tasks.py`), and Cloudflare Edge SecOps worker (`infra/secops-worker/`) monitoring rolling 15-minute LLM error rates, Celery DLQ growth, and edge threats, backed by `AlertDispatcher` (Redis `SET NX` 30-minute cooldown, PII redaction, SSRF-validated `ALERT_WEBHOOK_URL`) and verified via `tests/security/test_production_watchdog.py`.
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
- [x] **QA Workflow Coverage Audit:** Cross-checked roadmap/matrix workflows, stale Celery module paths, SQLite-compatible negative coverage, and focused quota/HITL gaps in `tests/`.
- [ ] **Tavily Integration (`marketing_advisor.py` & Onboarding):** Complete SSRF-safe adapter, XML prompt-injection tests, and weekly market-research scheduling.
- [ ] **Tiered Packaging (`Basic` vs. `Premium` + Taste Quotas):** Implement `PLAN_ENTITLEMENTS` and Next.js upgrade triggers.
- [ ] **HITL State Machine Upgrade:** Extend `PendingApproval` into a full suspend/resume execution state machine across `worker-reader` and `worker-writer`.
- [ ] **Live Incident Post-Mortem:** Configure live `ALERT_WEBHOOK_URL` on Hetzner VPS and document the first production anomaly detected and resolved via the Watchdog.
- [ ] **Guardrails & Sandboxing Showcase:** Maintain architectural case-study documentation highlighting `leadflow_reader` + `FORCE RLS` + Envoy/Wasm DLP egress filtering + fail-closed Hetzner config hardening.

---

## 🔮 TIER 2 & V2: Post-Pilot Scale & Enterprise Workflows (Deferred Until Pilot KPIs Met)

> **Rule:** Do not implement these workflows until the first Design Partner pilot validates unit economics and HITL accuracy.

### V2 AI & Active Closing Enhancements
1. **Telephony Phase 2 — Real-Time Call Copilot (Live Agent Assist):** Stream live call audio via Twilio/Vonage Media Streams WebSocket into low-latency streaming STT (**Soniox** or **Gladia** for fast spoken Hebrew & mid-sentence Hebrew/English code-switching, or **AssemblyAI** at `~$0.30–$0.45/hr` for native VoIP streaming) + a rolling 2–3 minute Redis context window; trigger a strong Gemini model on speaker turns/pauses using the reusable `call_copilot_service.py` + `pgvector` RAG to push **one sharp, non-salesy diagnostic follow-up question** (max 15 words) via SSE to the business owner's Next.js dashboard in real time.
2. **Overflow Lead Exchange Network (`src/modules/lead_exchange/`):** Fixed-commission referral marketplace for busy SMBs:
   - *SLA Watchdog:* Detects leads left unanswered past the tenant's configured SLA (e.g., 3 hours).
   - *Double Opt-In Privacy:* Requires tenant opt-in (`allow_overflow_routing=True`) and explicit WhatsApp consent from the lead (*"העסק עמוס כרגע — האם תרצה שאחבר אותך למומחה פנוי באזורך?"*) before sharing any contact details.
   - *RLS-Safe Immutable Handoff:* Marks the original lead `TRANSFERRED_OVERFLOW`, creates a clean new `Lead` record under the receiving tenant (never mutating `user_id` on existing rows), and logs the fixed commission in `referral_commissions`.
3. **Production Workflow Graph & Reflection (`src/core/ai/workflow_graph.py`):** Enable bounded single-pass self-reflection behind a feature flag for complex multi-turn objections without breaching the `7s` latency SLA.
4. **Interactive WhatsApp Rich Media (`WF #11`):** Upgrade plain-text replies to WhatsApp interactive buttons, list menus, and product catalogs.
5. **Dynamic Multi-Language Switching:** Auto-detect Hebrew, English, Russian, or Arabic on Turn 1 and adapt prompt localization seamlessly.
6. **Real-Time Sentiment & Escalation Alerts:** Push instant WhatsApp/Slack/SMS alerts to the business owner when frustration is detected (`needs_human_escalation=True`).
7. **Drip Re-Engagement Campaigns:** Automated 3-day and 7-day follow-up sequences for cold leads (using approved Meta templates).
8. **Prompt A/B Testing & Semantic Caching:** Split traffic across `system_instruction` variants and measure conversion impact via `/api/v1/insights/pilot-kpis`.

### V2 Integrations, UX & Enterprise Scale
9. **MCP-Powered Two-Way Calendar & CRM Sync:** Connect Google Calendar, HubSpot, Salesforce, and Morning through the Tenant-Scoped MCP Gateway so approved `PendingApproval` bookings sync without per-vendor glue code.
10. **Multi-Channel Fallback:** Automatic SMS/Email fallback when WhatsApp delivery fails.
11. **Frontend Polish & Growth:** Optimistic chat UI, skeleton loaders, dark/light theme, PWA installability, and public SEO `sitemap.xml` / `robots.txt`.
12. **Enterprise Governance & Self-Service:** DSAR/GDPR encrypted ZIP export endpoint, tenant API key rotation with 24h grace period, multi-user team roles per tenant, and agency white-label branding.
13. **Voice & Multi-Agent Frontier:** Full autonomous Voice Agent on Twilio Media Streams, outbound cold-list pacing, and specialized Sales-to-Support agent handoff.