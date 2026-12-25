#!/usr/bin/env bash
# Restore only into NEW test volumes; never erase active service volumes.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $# == 1 ]] || { echo "Usage: restore.sh PRIVATE_BACKUP_DIRECTORY"; exit 2; }
PYTHON=python3
if [[ -x .venv/Scripts/python.exe ]]; then PYTHON=.venv/Scripts/python.exe; fi
exec "$PYTHON" scripts/backup_project.py --restore-test --existing-backup "$1"
