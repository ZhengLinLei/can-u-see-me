#!/usr/bin/env bash
# Run the tests (no hardware, models or LLM needed).
#   ./TEST.sh               -> all tests
#   ./TEST.sh -k safety     -> any pytest option
# Uses VENV_DIR (default .venv); if it doesn't exist, creates it with only the test packages.
# Your .env is not used by the tests.
set -euo pipefail
cd "$(dirname "$0")"
. scripts/lib.sh
load_env

case "${1:-}" in -h|--help) sed -n '2,6p' "$0"; exit 0 ;; esac

PYTHON="${PYTHON:-python3}"
VENV_DIR="${VENV_DIR:-.venv}"
if [ ! -x "$VENV_DIR/bin/python" ]; then
  info "Creating $VENV_DIR with the test packages (./RUN.local.sh --install-only installs everything)"
  "$PYTHON" -m venv "$VENV_DIR"
fi
if ! "$VENV_DIR/bin/python" -c 'import pytest, numpy, yaml, cv2' >/dev/null 2>&1; then
  "$VENV_DIR/bin/python" -m pip install --quiet pytest numpy pyyaml opencv-python-headless
fi
exec "$VENV_DIR/bin/python" -m pytest "$@"
