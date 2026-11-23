"""Tests for System Health, Model Status, and Graceful Artifact Handling"""

from backend.app.ml_engine.model_loader import ModelRegistry


def test_health_endpoint(client):
    """Verifies that the /api/v1/health endpoint returns 200 OK and valid metadata."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert "app" in data
    assert "version" in data


def test_models_status_endpoint(client):
    """Verifies that /api/v1/models/status reports status for all 4 primary ML models."""
    response = client.get("/api/v1/models/status")
    assert response.status_code == 200
    data = response.json()
    assert data["total_models"] == 4
    assert "models" in data
    models = data["models"]
    assert "xgboost_forecaster" in models
    assert "conformal_uncertainty" in models
    assert "isolation_forest_anomaly" in models
    assert "supervised_ramp_model" in models

    # Check that each loaded model has valid structure
    for model_name, info in models.items():
        assert "loaded" in info
        assert "artifact_path" in info
        assert "model_type" in info


def test_graceful_missing_artifact_handling():
    """Verifies that missing model artifacts do not crash the app but report explicit error status."""
    reg = ModelRegistry()
    # Point to non-existent path
    reg.status["xgboost_forecaster"]["artifact_path"] = "/tmp/non_existent_model.joblib"
    reg.load_all()

    # The registry status should explicitly capture the failure
    status = reg.get_status()
    assert status["all_models_operational"] is False
    assert status["models"]["xgboost_forecaster"]["loaded"] is False
    assert "Failed to load XGBoost model" in status["models"]["xgboost_forecaster"]["error"]
