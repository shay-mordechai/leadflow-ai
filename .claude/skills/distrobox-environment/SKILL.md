---
name: distrobox-environment
description: Route backend (Python/Rust) and frontend (Node/npm/npx) commands into the devops-box Distrobox container on Fedora Kinoite. Use whenever running build, lint, test, or migration commands, or when node/npm/npx/python/ruff/cargo are missing in the current shell.
---

1. **Environment Layout (Fedora Kinoite Host vs. `devops-box`):**
   - The **Fedora Kinoite host** is immutable (בלתי ניתן לשינוי) and does **not** have `node`, `npm`, `npx`, `ruff`, `alembic`, or project Python dependencies installed.
   - The **`devops-box` container** (`fedora-toolbox:41`) contains **both** toolchains:
     - **Frontend:** `/usr/bin/node`, `/usr/bin/npm`, `/usr/bin/npx`
     - **Backend & Wasm:** `venv/bin/python`, `venv/bin/pytest`, `venv/bin/alembic`, `ruff`, `cargo`
   - Never run `sudo dnf` or `rpm-ostree` on the host.

2. **How to Execute Commands From the Host:**
   - Check if you are on the host (`! test -f /run/.containerenv`). When on the host, wrap commands with `distrobox enter devops-box`:
     ```bash
     # Frontend verification
     distrobox enter devops-box -- bash -lc "cd /var/home/shay0129/Code/Projects/leadflow-ai/frontend && npx tsc --noEmit && npm run lint && npm run build"

     # Backend verification
     distrobox enter devops-box -- bash -lc "cd /var/home/shay0129/Code/Projects/leadflow-ai && PATH=\"\$PWD/venv/bin:\$PATH\" ./scripts/verify_harness.sh"
     ```

3. **How to Execute Commands When Already Inside `devops-box`:**
   - If `test -f /run/.containerenv` is true, run commands directly without `distrobox enter`.
   - If you ever need a host-level command from inside `devops-box`, use `distrobox-host-exec <command>`.
