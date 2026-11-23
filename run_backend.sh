#!/usr/bin/env bash
set -e

# Determine project root (directory containing this script)
PROJECT_ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

# Activate the backend virtual environment
source "$PROJECT_ROOT/backend/venv/bin/activate"

# Add the project root to PYTHONPATH so `backend.app` can be imported
export PYTHONPATH="$PROJECT_ROOT"

# Start the FastAPI server with reload
uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload
