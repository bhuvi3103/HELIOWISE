#!/usr/bin/env bash
# Activate the backend virtual environment and run pytest with proper PYTHONPATH
set -e
# Change to the directory where this script lives (project root)
cd "$(dirname "${BASH_SOURCE[0]}")"
PROJECT_ROOT=$(pwd)
# Activate venv
source "$PROJECT_ROOT/backend/venv/bin/activate"
# Ensure the project root is on PYTHONPATH so imports like 'backend.app' work
export PYTHONPATH="$PROJECT_ROOT"
# Run pytest on the backend test suite
pytest -q "$PROJECT_ROOT/backend/tests"
# Propagate exit status
exit $?
