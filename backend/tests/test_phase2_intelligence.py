"""Unit & Integration Tests for HelioWise Phase 2 Intelligence Endpoints"""

import pytest
from fastapi.testclient import TestClient


def test_weather_endpoint(client: TestClient):
    resp = client.get("/api/v1/weather/INST_PUD_001")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "success"
    assert "current" in data
    assert "temperature_c" in data["current"]
    assert "cloud_cover_pct" in data["current"]
    assert len(data["hourly"]) > 0
    assert len(data["daily"]) > 0


def test_simulations_endpoint(client: TestClient):
    payload = {
        "installation_id": "INST_PUD_001",
        "scenario_name": "High Efficiency Bifacial Upgrade",
        "capacity_kw": 12.0,
        "efficiency_pct": 22.5,
        "degradation_pct": 1.5,
        "soiling_loss_pct": 2.0,
        "shading_loss_pct": 1.0,
        "battery_capacity_kwh": 10.0,
        "save_scenario": True,
    }
    resp = client.post("/api/v1/simulations", json=payload)
    assert resp.status_code == 200
    res = resp.json()
    assert "baseline_generation_kwh" in res
    assert "simulated_generation_kwh" in res
    assert "percent_change" in res
    assert "hourly_curve" in res
    assert len(res["hourly_curve"]) == 24

    # Test history retrieval
    hist_resp = client.get("/api/v1/simulations/INST_PUD_001")
    assert hist_resp.status_code == 200
    assert len(hist_resp.json()) >= 1


def test_financial_endpoints(client: TestClient):
    resp = client.get("/api/v1/financial/INST_PUD_001")
    assert resp.status_code == 200
    data = resp.json()
    assert "daily_savings" in data
    assert "monthly_savings" in data
    assert "simple_payback_years" in data
    assert data["currency"] == "INR"

    # Update config
    cfg_payload = {
        "installation_id": "INST_PUD_001",
        "electricity_tariff_per_kwh": 8.25,
        "currency": "INR",
    }
    update_resp = client.post("/api/v1/financial/configuration", json=cfg_payload)
    assert update_resp.status_code == 200
    assert update_resp.json()["electricity_tariff_per_kwh"] == 8.25


def test_battery_endpoints(client: TestClient):
    resp = client.get("/api/v1/battery/INST_PUD_001")
    assert resp.status_code == 200
    data = resp.json()
    assert "recommended_charge_window" in data
    assert "recommended_discharge_window" in data
    assert "dispatch_schedule" in data
    assert len(data["dispatch_schedule"]) == 24

    # Test transient optimization
    opt_payload = {
        "installation_id": "INST_PUD_001",
        "custom_capacity_kwh": 15.0,
        "custom_min_soc": 10.0,
        "custom_max_soc": 90.0,
    }
    opt_resp = client.post("/api/v1/battery/optimization", json=opt_payload)
    assert opt_resp.status_code == 200
    assert opt_resp.json()["battery_capacity_kwh"] == 15.0


def test_anomalies_and_health(client: TestClient):
    resp = client.get("/api/v1/anomalies/INST_PUD_001/health")
    assert resp.status_code == 200
    data = resp.json()
    assert "health_score" in data
    assert 0.0 <= data["health_score"] <= 100.0

    list_resp = client.get("/api/v1/anomalies")
    assert list_resp.status_code == 200
    assert isinstance(list_resp.json(), list)


def test_assistant_chat(client: TestClient):
    chat_payload = {
        "installation_id": "INST_PUD_001",
        "message": "How much energy will my plant generate tomorrow?",
    }
    resp = client.post("/api/v1/assistant/chat", json=chat_payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["role"] == "assistant"
    assert "Forecast" in data["content"] or "Expected Generation" in data["content"]

    hist_resp = client.get("/api/v1/assistant/history/INST_PUD_001")
    assert hist_resp.status_code == 200
    assert len(hist_resp.json()) >= 1


def test_map_summary(client: TestClient):
    resp = client.get("/api/v1/installations/map-summary")
    assert resp.status_code == 200
    sites = resp.json()
    assert len(sites) >= 2
    assert any("Puducherry" in s["name"] for s in sites)


def test_forecast_risk(client: TestClient):
    resp = client.get("/api/v1/forecast/risk/INST_PUD_001")
    assert resp.status_code == 200
    data = resp.json()
    assert "risk_level" in data
    assert data["risk_level"] in ["LOW", "MODERATE", "HIGH"]
    assert "confidence_score_pct" in data
