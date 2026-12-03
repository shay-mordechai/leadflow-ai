# LeadFlow AI (`leadflow-ai`) — Claude & Agent Guidelines

Read `AGENTS.md` and `.clinerules` alongside this file as the repository's source of truth for architecture, security, and verification.

## Core Architecture & Guardrails
- **Modular Monolith:** Keep shared primitives in `src/core/` and domain logic in `src/modules/{fast_response,active_closing,integrations,lead_exchange}/`. Never import legacy `src/services/` or `src/tasks/`.
- **PostgreSQL 15 + `pgvector` (`FORCE RLS`):** Enforce `FORCE ROW LEVEL SECURITY` (`SET LOCAL app.current_tenant_id`) on every tenant table and query with least-privilege roles (`leadflow_reader`, `leadflow_writer`, `leadflow_migrator`) and zero fail-open (`IS NULL`) bypasses. Local PostgreSQL tests must target `leadflow_test` (`127.0.0.1:5432`)—never `leadflow_prod`.
- **SQLite `:memory:` Fixture Rule:** Any test fixture using `SessionLocal()` must initialize schema when `engine.dialect.name == "sqlite"` (`Base.metadata.create_all(bind=engine)`).
- **LLM & Edge Guardrails:** Keep Gemini HTTP timeout at `7000ms`, output cap at `512` tokens, max turns at `15`, XML-frame untrusted inputs (`bleach` + XML tags), enforce `follow_redirects=False` and host/IP allowlists on outbound calls, and redact PII in logs/telemetry.
- **Worktree & Test Integrity:** Work only inside the active `git worktree` and assigned task scope; never weaken, delete, or skip existing test assertions in `tests/` to make a test pass.
- **Code Comments:** Write all code comments, docstrings, and commit messages in clear, professional technical English.

## Primary Verification Commands
```bash
ruff check src tests && ruff format --check src tests
venv/bin/alembic check
STORAGE_DIR=/tmp/leadflow-storage PATH="$PWD/venv/bin:$PATH" ./scripts/verify_harness.sh
```
