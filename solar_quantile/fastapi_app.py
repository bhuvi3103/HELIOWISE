#!/usr/bin/env python3
"""SolarSaathi - FastAPI Service for Uncertainty-Aware Solar Generation Quantile Forecasting
Exposes REST endpoints returning estimated 10th, 50th, and 90th percentile predictions.
"""

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from typing import List, Optional
import os

from solar_quantile.train_quantile_regression import predict_solar_quantiles

app = FastAPI(
    title="SolarSaathi Quantile Solar Forecasting API",
    description="Inference API serving uncertainty-aware 10th, 50th, and 90th percentile rooftop solar energy forecasts",
    version="1.0.0",
)

MODEL_PATH = os.getenv("QUANTILE_MODEL_PATH", "quantile_output/solar_quantile_pipeline.joblib")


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


class QuantileForecastResponse(BaseModel):
    q10_kw: float = Field(..., description="Estimated 10th percentile (lower bound of 80% interval)")
    q50_kw: float = Field(..., description="Estimated 50th percentile (median forecast)")
    q90_kw: float = Field(..., description="Estimated 90th percentile (upper bound of 80% interval)")
    interval_width_kw: float = Field(..., description="Estimated prediction interval width (q90 - q10)")
    unit: str = "kW"
    disclaimer: str = "Prediction intervals represent estimated uncertainty ranges, not guaranteed minimum/maximum generation."


class BatchQuantileForecastRequest(BaseModel):
    samples: List[SolarFeatureInput]


class BatchQuantileForecastResponse(BaseModel):
    forecasts: List[QuantileForecastResponse]


@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "SolarSaathi Quantile Forecasting"}


@app.post("/forecast/quantile", response_model=QuantileForecastResponse)
def forecast_single_quantile(features: SolarFeatureInput):
    """Predicts estimated 10th, 50th, and 90th percentile solar generation for a single time step."""
    try:
        data = features.dict()
        preds = predict_solar_quantiles(data, model_path=MODEL_PATH)
        res = preds[0]
        return QuantileForecastResponse(
            q10_kw=res["q10_kw"],
            q50_kw=res["q50_kw"],
            q90_kw=res["q90_kw"],
            interval_width_kw=res["interval_width_kw"],
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/forecast/quantile/batch", response_model=BatchQuantileForecastResponse)
def forecast_batch_quantile(payload: BatchQuantileForecastRequest):
    """Predicts estimated 10th, 50th, and 90th percentiles for multiple forecast steps (e.g. 24h horizon)."""
    try:
        items = [s.dict() for s in payload.samples]
        preds = predict_solar_quantiles(items, model_path=MODEL_PATH)
        responses = [
            QuantileForecastResponse(
                q10_kw=r["q10_kw"],
                q50_kw=r["q50_kw"],
                q90_kw=r["q90_kw"],
                interval_width_kw=r["interval_width_kw"],
            )
            for r in preds
        ]
        return BatchQuantileForecastResponse(forecasts=responses)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8003)
