#!/usr/bin/env bash
# macOS (Apple Silicon / Intel) installer: creates .venv with Python 3.12 and installs Playwright Chromium.
set -euo pipefail
cd "$(dirname "$0")/.."
PROJECT_DIR="$(pwd)"

PYTHON="${PYTHON:-}"
if [[ -z "$PYTHON" ]]; then
  for candidate in python3.12 /opt/homebrew/bin/python3.12 python3.13 python3.11; do
    if command -v "$candidate" >/dev/null 2>&1; then PYTHON="$candidate"; break; fi
  done
fi
if [[ -z "$PYTHON" ]] && command -v uv >/dev/null 2>&1; then
  uv python install 3.12
  PYTHON="$(uv python find 3.12)"
fi
[[ -n "$PYTHON" ]] || { echo "Python 3.11-3.13 not found. Run: brew install python@3.12" >&2; exit 1; }
"$PYTHON" -c 'import sys; raise SystemExit(0 if (3, 11) <= sys.version_info[:2] <= (3, 13) else 1)' \
  || { echo "$PYTHON must be Python 3.11-3.13" >&2; exit 1; }

[[ -x .venv/bin/python ]] || "$PYTHON" -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e .
export PLAYWRIGHT_BROWSERS_PATH="$PROJECT_DIR/.ms-playwright"
.venv/bin/python -m playwright install chromium

[[ -f .env ]] || cp .env.example .env

cat <<MSG
Install complete.
Local debug:  $PROJECT_DIR/.venv/bin/python $PROJECT_DIR/server.py
Claude Desktop entry (~/Library/Application Support/Claude/claude_desktop_config.json):
  "command": "$PROJECT_DIR/.venv/bin/python",
  "args": ["$PROJECT_DIR/server.py"]
See config_examples/claude-desktop-mac.json for the full entry.
MSG
