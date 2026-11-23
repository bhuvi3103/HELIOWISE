#!/usr/bin/env python3
"""SolarSaathi - FastAPI Service for XGBoost Solar Power Generation Forecasting
Exposes REST endpoints for the XGBoost gradient boosting model with robust input validation.
"""

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from typing import List, Optional
import os

from solar_xgboost.train_xgboost import predict_solar_xgb

app = FastAPI(
    title="SolarSaathi XGBoost Solar Forecasting API",
    description="Inference API serving XGBoost gradient boosted rooftop solar energy forecasts",
    version="1.0.0",
)

MODEL_PATH = os.getenv("XGB_MODEL_PATH", "xgboost_output/solar_xgboost_pipeline.joblib")


class SolarFeatureInput(BaseModel):
    timestamp: Optional[str] = Field(None, description="ISO timestamp (e.g. 2026-11-02T12:00:00)")
    ghi_w_m2: float = Field(..., description="Global Horizontal Irradiance in W/m^2", ge=0.0)
    dni_w_m2: Optional[float] = Field(0.0, description="Direct Normal Irradiance in W/m^2", ge=0.0)
    dhi_w_m2: Optional[float] = Field(0.0, description="Diffuse Horizontal Irradiance in W/m^2", ge=0.0)
    ambient_temp_c: float = Field(..., description="Ambient temperature in Celsius")
    module_temp_c: Optional[float] = Field(None, description="PV module temperature in Celsius")
    relative_humidity_pct: Optional[float] = Field(50.0, description="Relative humidity in percentage (0-100)", ge=0.0, le=100.0)
    cloud_cover_pct: Optional[float] = Field(0.0, description="Cloud cover percentage (0-100)", ge=0.0, le=100.0)
    target_lag_24h: Optional[float] = Field(0.0, description="Observed generation 24 hours ago in kW", ge=0.0)
    target_lag_48h: Optional[float] = Field(0.0, description="Observed generation 48 hours ago in kW", ge=0.0)
    rolling_mean_24h: Optional[float] = Field(0.0, description="Rolling mean generation over past 24 hours in kW", ge=0.0)
    rolling_std_24h: Optional[float] = Field(0.0, description="Rolling std generation over past 24 hours in kW", ge=0.0)
    rolling_max_24h: Optional[float] = Field(0.0, description="Rolling max generation over past 24 hours in kW", ge=0.0)


class BatchForecastRequest(BaseModel):
    samples: List[SolarFeatureInput]


class ForecastResponse(BaseModel):
    forecast_kw: float
    unit: str = "kW"


class BatchForecastResponse(BaseModel):
    forecasts_kw: List[float]
    unit: str = "kW"


@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "SolarSaathi XGBoost Forecasting"}


@app.post("/forecast", response_model=ForecastResponse)
def forecast_single(features: SolarFeatureInput):
    """Predicts rooftop solar generation (kW) for a single time step using XGBoost."""
    try:
        data = features.dict()
        preds = predict_solar_xgb(data, model_path=MODEL_PATH)
        return ForecastResponse(forecast_kw=preds[0])
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/forecast/batch", response_model=BatchForecastResponse)
def forecast_batch(payload: BatchForecastRequest):
    """Predicts rooftop solar generation (kW) for multiple forecast steps using XGBoost."""
    try:
        items = [sample.dict() for sample in payload.samples]
        preds = predict_solar_xgb(items, model_path=MODEL_PATH)
        return BatchForecastResponse(forecasts_kw=preds)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8002)
