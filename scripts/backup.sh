#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHON=python3
if [[ -x .venv/Scripts/python.exe ]]; then PYTHON=.venv/Scripts/python.exe; fi
exec "$PYTHON" scripts/backup_project.py "$@"
