---
name: merge-parallel-worktrees
description: Merge completed parallel git worktree branches into main cleanly, unify divergent Alembic migration heads, run full harness verification, and prune temporary worktrees. Use when integrating parallel agent branches back into main.
---

1. **Pre-Merge Hygiene & Symlink Exclusion:**
   - Commit pending work inside each active worktree while excluding `venv` symlinks (`git reset HEAD -- venv`) and reverting accidental changes to `docs/EVAL_BENCHMARK_REPORT.md`.
2. **Ordered Merge Into `main`:**
   - Checkout `main` and merge branches one by one with `git merge --no-ff <branch>`: merge low-overlap branches first, then branches touching shared pipeline files (`whatsapp_pipeline.py`), and finally branches with schema migrations.
   - If a merge conflict occurs, preserve all non-conflicting feature hooks from both sides, verify with `git diff --check`, and commit the resolution.
3. **Unify Alembic Heads (`alembic merge heads`):**
   - Run `venv/bin/alembic heads`. Whenever parallel branches create multiple heads, run:
     ```bash
     venv/bin/alembic merge heads -m "merge parallel feature migrations"
     ruff check --fix alembic/versions/
     ```
   - Confirm `venv/bin/alembic heads` outputs exactly one `(head)`.
4. **Full Verification & Worktree Pruning:**
   - Run `ruff format src tests alembic`, `ruff check src tests alembic`, and `./scripts/verify_harness.sh` with disposable `GOOGLE_API_KEY`, `ENCRYPTION_KEY`, `ENVIRONMENT=test`, and isolated `STORAGE_DIR`.
   - Revert `docs/EVAL_BENCHMARK_REPORT.md` if touched by tests, push `main`, remove merged worktrees (`git worktree remove --force` + `git worktree prune`), and delete merged feature branches.
