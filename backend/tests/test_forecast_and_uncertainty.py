"""Tests for Solar Generation Forecasting & Conformal Uncertainty Estimation"""


def test_single_forecast_prediction(client):
    """Verifies single-point forecast generation and response schema."""
    payload = {
        "timestamp": "2026-11-02T12:00:00+05:30",
        "installation_id": "INST_CHE_001",
        "ghi_w_m2": 820.0,
        "dni_w_m2": 650.0,
        "dhi_w_m2": 170.0,
        "ambient_temp_c": 32.5,
        "relative_humidity_pct": 48.0,
        "cloud_cover_pct": 12.0,
    }
    response = client.post("/api/v1/forecast/predict", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["total_samples"] == 1
    assert data["unit"] == "kW"
    assert len(data["forecasts"]) == 1
    fc = data["forecasts"][0]
    assert "forecast_kw" in fc
    assert fc["forecast_kw"] > 0.0  # Generation should be positive under 820 W/m2 GHI
    assert "XGBoost" in fc["model_used"]


def test_batch_forecast_prediction(client):
    """Verifies multi-step batch forecast prediction."""
    payload = {
        "samples": [
            {
                "timestamp": "2026-11-02T12:00:00+05:30",
                "ghi_w_m2": 800.0,
                "ambient_temp_c": 32.0,
            },
            {
                "timestamp": "2026-11-02T13:00:00+05:30",
                "ghi_w_m2": 750.0,
                "ambient_temp_c": 33.0,
            },
        ]
    }
    response = client.post("/api/v1/forecast/predict", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["total_samples"] == 2
    assert len(data["forecasts"]) == 2
    for fc in data["forecasts"]:
        assert fc["forecast_kw"] >= 0.0


def test_forecast_request_validation(client):
    """Verifies that invalid input data (e.g. negative irradiance) is caught by Pydantic validation."""
    invalid_payload = {
        "timestamp": "2026-11-02T12:00:00+05:30",
        "ghi_w_m2": -150.0,  # Invalid negative irradiance
        "ambient_temp_c": 30.0,
    }
    response = client.post("/api/v1/forecast/predict", json=invalid_payload)
    assert response.status_code == 422  # Pydantic validation error


def test_conformal_uncertainty_bounds(client):
    """Verifies Conformal Prediction interval output and confirms no crossing violations."""
    payload = {
        "samples": [
            {
                "timestamp": "2026-11-02T12:00:00+05:30",
                "ghi_w_m2": 850.0,
                "ambient_temp_c": 32.0,
            },
            {
                "timestamp": "2026-11-02T13:00:00+05:30",
                "ghi_w_m2": 780.0,
                "ambient_temp_c": 33.0,
            },
        ],
        "confidence_level": 0.90,
        "adaptive": True,
    }
    response = client.post("/api/v1/forecast/uncertainty", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["nominal_confidence"] == 0.90
    assert data["total_predictions"] == 2
    for pt in data["intervals"]:
        assert pt["lower_bound_p10_kw"] <= pt["upper_bound_p90_kw"]
        assert pt["crossing_violations_detected"] is False
        assert pt["interval_width_kw"] >= 0.0


def test_forecast_timeline_24h(client):
    """Verifies that 24h forecast timeline returns 24 hourly data points with realistic diurnal pattern."""
    response = client.get("/api/v1/forecast/timeline?installation_id=INST_PUD_001&range=24h")
    assert response.status_code == 200
    data = response.json()
    assert data["selected_range"] == "24h"
    assert data["forecast_resolution"] == "hourly"
    assert len(data["data_points"]) == 24
    assert data["total_data_points"] == 24

    points = data["data_points"]
    summary = data["summary"]

    # Sum of hourly energy must equal summary total_energy_kwh (within floating point precision)
    sum_energy = sum(p["predicted_energy_kwh"] for p in points)
    assert abs(summary["total_energy_kwh"] - sum_energy) < 0.1

    # Nighttime hours must be zero
    night_points = [p for p in points if p.get("is_day") == 0]
    for np in night_points:
        assert np["predicted_power_kw"] == 0.0
        assert np["predicted_energy_kwh"] == 0.0

    # Daylight peak must be positive
    assert summary["peak_power_kw"] > 0.0
    assert summary["total_energy_kwh"] > 0.0


def test_forecast_timeline_7d(client):
    """Verifies that 7d forecast timeline returns 7 distinct daily aggregated data points."""
    response = client.get("/api/v1/forecast/timeline?installation_id=INST_PUD_001&range=7d")
    assert response.status_code == 200
    data = response.json()
    assert data["selected_range"] == "7d"
    assert data["forecast_resolution"] == "daily"
    assert len(data["data_points"]) == 7

    points = data["data_points"]
    summary = data["summary"]

    # Verify that days are distinct dates
    dates = [p["timestamp"] for p in points]
    assert len(set(dates)) == 7

    # Verify predictions are NOT hardcoded identical clones
    energies = [p["predicted_energy_kwh"] for p in points]
    assert len(set(energies)) > 1, "7-day predictions must vary across different days"

    # Verify daily energy sums to total
    sum_energy = sum(energies)
    assert abs(summary["total_energy_kwh"] - sum_energy) < 0.1
    assert summary["total_energy_kwh"] > 100.0


def test_forecast_timeline_30d(client):
    """Verifies that 30d forecast timeline returns 30 daily data points with transparent data source."""
    response = client.get("/api/v1/forecast/timeline?installation_id=INST_PUD_001&range=30d")
    assert response.status_code == 200
    data = response.json()
    assert data["selected_range"] == "30d"
    assert data["forecast_resolution"] == "daily"
    assert len(data["data_points"]) == 30

    points = data["data_points"]
    summary = data["summary"]

    dates = [p["timestamp"] for p in points]
    assert len(set(dates)) == 30

    # 30-day energy must exceed 7-day energy
    assert summary["total_energy_kwh"] > 1000.0
    assert summary["avg_daily_energy_kwh"] is not None
    assert summary["production_trend"] is not None


def test_forecast_timeline_range_distinction(client):
    """Verifies that 24h, 7d, and 30d endpoints return strictly distinct datasets, resolutions, and totals."""
    r24 = client.get("/api/v1/forecast/timeline?range=24h").json()
    r7 = client.get("/api/v1/forecast/timeline?range=7d").json()
    r30 = client.get("/api/v1/forecast/timeline?range=30d").json()

    # Data points counts must differ
    assert len(r24["data_points"]) == 24
    assert len(r7["data_points"]) == 7
    assert len(r30["data_points"]) == 30

    # Resolutions must match specification
    assert r24["forecast_resolution"] == "hourly"
    assert r7["forecast_resolution"] == "daily"
    assert r30["forecast_resolution"] == "daily"

    # Totals must be scaled to the respective timeframes
    assert r24["summary"]["total_energy_kwh"] < r7["summary"]["total_energy_kwh"]
    assert r7["summary"]["total_energy_kwh"] < r30["summary"]["total_energy_kwh"]

