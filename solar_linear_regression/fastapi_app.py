#!/usr/bin/env python3
"""SolarSaathi - FastAPI Service for Solar Power Generation Forecasting
Exposes REST endpoints for the Linear Regression Forecasting model.
"""

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from typing import List, Optional
import os

from solar_linear_regression.train_linear_regression import predict_solar_generation

app = FastAPI(
    title="SolarSaathi Solar Forecasting API",
    description="Inference API serving Linear Regression rooftop solar energy forecasts",
    version="1.0.0",
)

MODEL_PATH = os.getenv("MODEL_PATH", "regression_output/solar_linear_regression_pipeline.joblib")


class SolarFeatureInput(BaseModel):
    ghi_w_m2: float = Field(..., description="Global Horizontal Irradiance in W/m^2", ge=0.0)
    dni_w_m2: Optional[float] = Field(0.0, description="Direct Normal Irradiance in W/m^2", ge=0.0)
    dhi_w_m2: Optional[float] = Field(0.0, description="Diffuse Horizontal Irradiance in W/m^2", ge=0.0)
    ambient_temp_c: float = Field(..., description="Ambient temperature in Celsius")
    module_temp_c: Optional[float] = Field(None, description="PV module temperature in Celsius")
    relative_humidity_pct: Optional[float] = Field(50.0, description="Relative humidity in percentage (0-100)", ge=0.0, le=100.0)
    cloud_cover_pct: Optional[float] = Field(0.0, description="Cloud cover percentage (0-100)", ge=0.0, le=100.0)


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
    return {"status": "healthy", "service": "SolarSaathi Forecasting"}


@app.post("/forecast", response_model=ForecastResponse)
def forecast_single(features: SolarFeatureInput):
    """Predicts rooftop solar generation (kW) for a single time step."""
    try:
        data = features.dict()
        # If module_temp_c is not provided, estimate via NOCT formula: T_mod = T_amb + GHI * 0.03
        if data["module_temp_c"] is None:
            data["module_temp_c"] = data["ambient_temp_c"] + (data["ghi_w_m2"] / 800.0) * 25.0

        preds = predict_solar_generation(data, model_path=MODEL_PATH)
        return ForecastResponse(forecast_kw=preds[0])
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/forecast/batch", response_model=BatchForecastResponse)
def forecast_batch(payload: BatchForecastRequest):
    """Predicts rooftop solar generation (kW) for multiple forecast steps (e.g. 24h horizon)."""
    try:
        items = []
        for sample in payload.samples:
            d = sample.dict()
            if d["module_temp_c"] is None:
                d["module_temp_c"] = d["ambient_temp_c"] + (d["ghi_w_m2"] / 800.0) * 25.0
            items.append(d)

        preds = predict_solar_generation(items, model_path=MODEL_PATH)
        return BatchForecastResponse(forecasts_kw=preds)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
