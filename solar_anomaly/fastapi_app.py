#!/usr/bin/env python3
"""SolarSaathi - FastAPI Service for Solar Generation Anomaly Detection
Exposes REST endpoints that score real-time rooftop solar telemetry for operational anomalies
using the trained Isolation Forest model.
"""

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from typing import List, Optional
import os

from solar_anomaly.train_anomaly_detector import detect_solar_anomaly

app = FastAPI(
    title="SolarSaathi Solar Anomaly Detection API",
    description="Inference API serving Isolation Forest anomaly detection for rooftop solar systems",
    version="1.0.0",
)

MODEL_PATH = os.getenv("ANOMALY_MODEL_PATH", "anomaly_output/solar_isolation_forest.joblib")


class TelemetryInput(BaseModel):
    timestamp: Optional[str] = Field(None, description="ISO timestamp (e.g. 2026-11-02T13:00:00)")
    generation_kw: float = Field(..., description="Observed solar generation in kW", ge=0.0)
    ghi_w_m2: float = Field(..., description="Global Horizontal Irradiance in W/m^2", ge=0.0)
    dni_w_m2: Optional[float] = Field(0.0, description="Direct Normal Irradiance in W/m^2", ge=0.0)
    dhi_w_m2: Optional[float] = Field(0.0, description="Diffuse Horizontal Irradiance in W/m^2", ge=0.0)
    ambient_temp_c: float = Field(..., description="Ambient temperature in Celsius")
    module_temp_c: Optional[float] = Field(None, description="PV module temperature in Celsius")
    relative_humidity_pct: Optional[float] = Field(50.0, description="Relative humidity in percentage (0-100)", ge=0.0, le=100.0)
    cloud_cover_pct: Optional[float] = Field(0.0, description="Cloud cover percentage (0-100)", ge=0.0, le=100.0)


class AnomalyResponse(BaseModel):
    is_anomaly: bool = Field(..., description="True if observation is flagged as an anomaly")
    anomaly_score: float = Field(..., description="Normalized anomaly score between 0.0 (normal) and 1.0 (highly anomalous)")
    severity: str = Field(..., description="'normal' | 'low' | 'medium' | 'high'")
    explanation: str = Field(..., description="Interpretation of the statistical pattern")
    interpretation_caveat: str = (
        "Statistical anomaly detected; does not guarantee physical equipment failure or inverter breakdown."
    )


class BatchTelemetryRequest(BaseModel):
    samples: List[TelemetryInput]


class BatchAnomalyResponse(BaseModel):
    results: List[AnomalyResponse]


@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "SolarSaathi Anomaly Detection"}


@app.post("/anomaly/detect", response_model=AnomalyResponse)
def detect_single(telemetry: TelemetryInput):
    """Evaluates a single telemetry record for operational anomalies."""
    try:
        data = telemetry.dict()
        res = detect_solar_anomaly(data, model_path=MODEL_PATH)
        return AnomalyResponse(**res[0])
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/anomaly/detect/batch", response_model=BatchAnomalyResponse)
def detect_batch(payload: BatchTelemetryRequest):
    """Evaluates a batch of historical or stream telemetry records for anomalies."""
    try:
        items = [s.dict() for s in payload.samples]
        res = detect_solar_anomaly(items, model_path=MODEL_PATH)
        return BatchAnomalyResponse(results=[AnomalyResponse(**r) for r in res])
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8006)
