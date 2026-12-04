---
name: worktree-scope-hygiene
description: Enforce strict git worktree scope, prevent unintended diffs in docs/EVAL_BENCHMARK_REPORT.md, ROADMAP.md, prompts_ready.md, or venv symlinks, and verify clean git status before finishing. Use whenever editing files in a worktree or preparing a commit.
---

1. Verify `pwd` and `git branch --show-current` before editing any file.
2. Never stage or commit `venv` symlinks (`git reset HEAD -- venv` if created for local test execution).
3. After running `./scripts/verify_harness.sh` or eval benchmarks, inspect `git status --short`:
   - Revert unintended modifications to `docs/EVAL_BENCHMARK_REPORT.md`, `ROADMAP.md`, or `prompts_ready.md` (`git checkout -- docs/EVAL_BENCHMARK_REPORT.md`) unless explicitly requested by the task.
4. Run `git diff --stat` and `git diff --check` to confirm all changes stay strictly inside the assigned ticket scope.
