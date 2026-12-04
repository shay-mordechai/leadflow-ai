---
name: python-verification
description: Run Python formatting, Ruff linting, and the LeadFlow verification harness reliably with isolated storage and required test environment variables. Use before declaring any backend or test task complete.
---

1. Format modified Python files first so `ruff format --check` never fails on newly written code:
   ```bash
   venv/bin/ruff format src tests alembic
   venv/bin/ruff check src tests alembic

```

2. Run the verification harness with isolated `STORAGE_DIR` and disposable test secrets so OTP/encryption and LLM initialization tests pass offline:
```bash
GOOGLE_API_KEY=dummy-test-key \
ENVIRONMENT=test \
ENCRYPTION_KEY=MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA= \
DATABASE_URL="sqlite+aiosqlite:///:memory:" \
STORAGE_DIR="/tmp/leadflow-storage-$(basename "$PWD")" \
PATH="$PWD/venv/bin:$PATH" ./scripts/verify_harness.sh

```


3. Revert `docs/EVAL_BENCHMARK_REPORT.md` if modified as a side effect of running the harness.
