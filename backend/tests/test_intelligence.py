"""Tests for Operational Risk Intelligence (Anomaly & Ramp Alerts)"""


def test_anomaly_check_endpoint(client):
    """Verifies operational anomaly checking response structure."""
    payload = {
        "timestamp": "2026-11-02T12:00:00+05:30",
        "installation_id": "INST_CHE_001",
        "generation_kw": 3.8,
        "ghi_w_m2": 800.0,
        "dni_w_m2": 600.0,
        "dhi_w_m2": 200.0,
        "ambient_temp_c": 32.0,
    }
    response = client.post("/api/v1/intelligence/anomaly-check", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "is_anomaly" in data
    assert isinstance(data["is_anomaly"], bool)
    assert "anomaly_score" in data
    assert 0.0 <= data["anomaly_score"] <= 1.0
    assert data["severity"] in ["normal", "low", "medium", "high"]
    assert "interpretation_caveat" in data


def test_ramp_alert_endpoint(client):
    """Verifies 1-hour advance down-ramp early warning response structure."""
    payload = {
        "timestamp": "2026-11-02T13:00:00+05:30",
        "installation_id": "INST_CHE_001",
        "generation_kw": 3.5,
        "ghi_w_m2": 820.0,
        "dni_w_m2": 640.0,
        "dhi_w_m2": 180.0,
        "ambient_temp_c": 31.0,
    }
    response = client.post("/api/v1/intelligence/ramp-alert", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "down_ramp_alert" in data
    assert isinstance(data["down_ramp_alert"], bool)
    assert "down_ramp_probability" in data
    assert 0.0 <= data["down_ramp_probability"] <= 1.0
    assert data["forecast_horizon_hours"] == 1
    assert "warning_lead_time" in data
    assert "operational_caveat" in data
