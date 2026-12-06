#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/backend"
[ -f .env ] || cp .env.example .env
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-tested.txt
echo 'Open http://127.0.0.1:8000 after startup. Keep this terminal open.'
exec .venv/bin/python run.py
