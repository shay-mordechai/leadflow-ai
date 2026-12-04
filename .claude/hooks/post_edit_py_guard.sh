#!/usr/bin/env bash
set -euo pipefail

PAYLOAD="$(cat)"
FILE_PATH="$(python3 -c 'import json, sys; d=json.loads(sys.argv[1]); print(d.get("tool_input", {}).get("file_path", "") or d.get("file_path", ""))' "$PAYLOAD" 2>/dev/null || true)"

if [[ -z "$FILE_PATH" || "$FILE_PATH" != *.py || ! -f "$FILE_PATH" ]]; then
    exit 0
fi

case "$FILE_PATH" in
    *.env* | *.pem | *.key | *.crt | */terraform/*.tfstate* | */storage/pdfs/*)
        exit 0
        ;;
esac

PYTHON_BIN="python3"
RUFF_BIN="ruff"
if [[ -x "./venv/bin/python" ]]; then
    PYTHON_BIN="./venv/bin/python"
fi
if [[ -x "./venv/bin/ruff" ]]; then
    RUFF_BIN="./venv/bin/ruff"
fi

"$PYTHON_BIN" -m py_compile "$FILE_PATH"
if command -v "$RUFF_BIN" >/dev/null 2>&1 || [[ -x "$RUFF_BIN" ]]; then
    "$RUFF_BIN" check "$FILE_PATH"
fi
