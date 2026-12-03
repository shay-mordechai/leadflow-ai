# LeadFlow AI (`leadflow-ai`) — Agent Entrypoint (`AGENTS.md`)

Read `.clinerules` and `CLAUDE.md` as the primary architecture, security, and verification rules for this repository.

## Core Invariants
- **Modular Monolith:** Keep shared infrastructure in `src/core/` and domain logic in `src/modules/{fast_response,active_closing,integrations,lead_exchange}/`. Never import legacy `src/services/` or `src/tasks/`.
- **PostgreSQL 15 + `pgvector` (`FORCE RLS`):** Enforce `FORCE ROW LEVEL SECURITY` (`SET LOCAL app.current_tenant_id`) on every tenant-scoped table and query with least-privilege roles (`leadflow_reader`, `leadflow_writer`, `leadflow_migrator`) and zero fail-open (`IS NULL`) bypasses. Local PostgreSQL tests target `leadflow_test` (`127.0.0.1:5432`)—never `leadflow_prod`.
- **SQLite `:memory:` Fixture Rule:** Any test fixture using `SessionLocal()` must initialize schema when `engine.dialect.name == "sqlite"` (`Base.metadata.create_all(bind=engine)`).
- **Security, AI & Reliability:** Validate webhook signatures (`401`/`403`), normalize E.164 (`+972...`) before idempotency (`SET NX`), enforce SSRF allowlists (`follow_redirects=False`, no private/loopback IPs), redact PII in logs/telemetry, preserve atomic quotas (`HTTP 402`), and keep Gemini HTTP timeout at `7000ms` (`512` max output tokens, `15`-turn cap).
- **Worktree & Test Discipline:** Work strictly inside the assigned `git worktree` and task scope; never weaken, delete, or skip existing test assertions in `tests/` to make a test pass.
- **Code Comments:** Write all code comments, docstrings, and commit messages in clear, professional technical English.

## Verification Commands
```bash
ruff check src tests && ruff format --check src tests
venv/bin/alembic check
STORAGE_DIR=/tmp/leadflow-storage PATH="$PWD/venv/bin:$PATH" ./scripts/verify_harness.sh
```
