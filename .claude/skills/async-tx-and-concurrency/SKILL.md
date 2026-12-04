---
name: async-tx-and-concurrency
description: Prevent SQLAlchemy connection pool exhaustion, race conditions on quotas/assignments, and PostgreSQL RLS context leaks in async routes and Celery tasks. Use when writing DB transactions, quota deductions, or external I/O orchestration.
---

1. **Never Hold DB Sessions Across External I/O:**
   - Commit or close SQLAlchemy sessions before awaiting slow external HTTP requests, file uploads, or Gemini LLM inference so connection pool slots are never held idle during network latency (זמן המתנה לרשת).
   - Open a short-lived session after external I/O completes to persist results.
2. **Atomic Concurrency Controls (Zero Race Conditions):**
   - Never use non-atomic read-then-write checks for usage quotas, billing credits, or lead assignment counters.
   - Use atomic SQL (`UPDATE ... WHERE ... RETURNING` or `SELECT ... FOR UPDATE`) or atomic Redis operations (`INCR`, `DECRBY`, `SET NX`) so parallel workers cannot overspend quotas or double-assign leads.
3. **PostgreSQL `FORCE RLS` Context Cleanup:**
   - Bind tenant context (`SET LOCAL app.current_tenant_id` or `set_current_tenant_context`) inside a `try...finally` block that always calls `reset_current_tenant_context`, preventing cross-tenant context leakage across pooled connections.
4. **Required Tests:**
   - Verify rollback/credit release on downstream failure and test concurrent/repeated requests to confirm quota and assignment invariants hold.
