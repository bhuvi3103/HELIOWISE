"""Pytest Configuration & Fixtures for HelioWise Backend Tests"""

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.ml_engine.model_loader import model_registry


@pytest.fixture(scope="session")
def client():
    """Initializes FastAPI TestClient with application lifespan active."""
    with TestClient(app) as test_client:
        yield test_client
