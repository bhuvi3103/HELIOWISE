#!/usr/bin/env python3
"""SolarSaathi - FastAPI Service for Solar Generation Ramp Prediction
===================================================================
Exposes REST endpoints serving the trained supervised ramp model to warn
home energy systems and grid operators of sudden impending solar power drops.
"""

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
import os

from solar_ramp.train_ramp_model import predict_solar_ramp

app = FastAPI(
    title="SolarSaathi Solar Ramp Prediction API",
    description="Supervised ML service predicting sudden generation drops and ramps over future forecast horizons",
    version="1.0.0",
)

MODEL_PATH = os.getenv("RAMP_MODEL_PATH", "ramp_output/solar_ramp_model.joblib")


class TelemetryObservation(BaseModel):
    timestamp: Optional[str] = Field(None, description="ISO timestamp (e.g. 2026-11-02T13:00:00)")
    generation_kw: float = Field(..., description="Current observed generation in kW", ge=0.0)
    ghi_w_m2: float = Field(..., description="Global Horizontal Irradiance in W/m^2", ge=0.0)
    dni_w_m2: Optional[float] = Field(0.0, description="Direct Normal Irradiance in W/m^2", ge=0.0)
    dhi_w_m2: Optional[float] = Field(0.0, description="Diffuse Horizontal Irradiance in W/m^2", ge=0.0)
    ambient_temp_c: float = Field(..., description="Ambient temperature in Celsius")
    module_temp_c: Optional[float] = Field(None, description="PV module temperature in Celsius")
    relative_humidity_pct: Optional[float] = Field(50.0, description="Relative humidity in percentage (0-100)", ge=0.0, le=100.0)
    cloud_cover_pct: Optional[float] = Field(0.0, description="Cloud cover percentage (0-100)", ge=0.0, le=100.0)


class RampPredictionResponse(BaseModel):
    down_ramp_alert: bool = Field(..., description="True if a sharp generation drop is predicted")
    down_ramp_probability: float = Field(..., description="Calibrated probability of down-ramp occurrence")
    decision_threshold: float = Field(..., description="Operational decision cutoff tuned on PR curve")
    severity: str = Field(..., description="'HIGH' | 'MODERATE' | 'NONE'")
    forecast_horizon_hours: int = Field(..., description="Forecast horizon in hours")
    warning_lead_time: str = Field(..., description="Advance warning lead time before event onset")
    description: str = Field(..., description="Operational interpretation and expected change")
    operational_caveat: str = (
        "Ramp alerts predict sudden meteorological/solar fuel fluctuations (e.g. cloud occlusion); "
        "they do not denote confirmed hardware failure or inverter tripping."
    )


class BatchRampRequest(BaseModel):
    observations: List[TelemetryObservation]


class BatchRampResponse(BaseModel):
    predictions: List[RampPredictionResponse]


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "SolarSaathi Ramp Prediction",
        "model_available": os.path.exists(MODEL_PATH),
    }


@app.post("/ramp/predict", response_model=RampPredictionResponse)
def predict_single_ramp(telemetry: TelemetryObservation):
    """Predicts impending generation drops for a single rooftop solar observation."""
    if not os.path.exists(MODEL_PATH):
        raise HTTPException(status_code=503, detail="Trained ramp model not loaded on server.")

    results = predict_solar_ramp(telemetry.dict(), model_path=MODEL_PATH)
    return results[0]


@app.post("/ramp/predict/batch", response_model=BatchRampResponse)
def predict_batch_ramps(batch: BatchRampRequest):
    """Predicts impending generation drops for a sequence of observations."""
    if not os.path.exists(MODEL_PATH):
        raise HTTPException(status_code=503, detail="Trained ramp model not loaded on server.")

    records = [obs.dict() for obs in batch.observations]
    results = predict_solar_ramp(records, model_path=MODEL_PATH)
    return {"predictions": results}
