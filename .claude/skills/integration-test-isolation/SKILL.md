---
name: integration-test-isolation
description: Prevent PostgreSQL duplicate-key collisions, stale test state, and unisolated Redis/Celery/storage calls across integration and security test suites (such as leadflow_test and tests/test_call_copilot.py). Use when writing, debugging, or refactoring database, webhook, or integration tests.
---

1. **Database Target & SQLite Compatibility:**
   - Target `leadflow_test` (`127.0.0.1:5432`) exclusively for local PostgreSQL tests—never `leadflow_prod`.
   - In any fixture using `SessionLocal()`, initialize tables when running on SQLite:
     `if engine.dialect.name == "sqlite": Base.metadata.create_all(bind=engine)`.
2. **Unique Per-Test Identities (Zero Duplicate Keys):**
   - Never hardcode static emails, E.164 phone numbers, `CallSid` values, `external_id`s, or UUIDs across tests (especially in `tests/test_call_copilot.py` and shared PostgreSQL suites).
   - Generate unique values per test (`uuid4().hex`, unique phone suffixes, unique `CallSid`s) so repeated runs on a persistent test database never fail with `UniqueViolation` / duplicate-key errors.
3. **Deterministic Cleanup & Dependency Overrides:**
   - Delete created rows in `try...finally` blocks or fixture teardowns in reverse foreign-key order (with active tenant RLS context when required).
   - Manage FastAPI `app.dependency_overrides` strictly inside pytest fixtures with proper setup and restoration—never mutate overrides globally at import time.
4. **Redis, Celery & Storage Isolation:**
   - Mock or isolate Redis locks/quotas and concrete Celery `.delay()` / `.apply_async()` calls unless testing a live service explicitly.
   - Always pass an isolated `STORAGE_DIR` (e.g., `/tmp/leadflow-storage-<suite>`) so parallel runs never collide on disk artifacts.
