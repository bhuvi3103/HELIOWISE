#!/usr/bin/env python3
"""SolarSaathi - FastAPI Service for Conformal Prediction Uncertainty Quantification
Exposes REST endpoints returning statistically calibrated prediction intervals [lower, upper]
at configurable confidence levels (e.g. 90%, 80%, 95%).
"""

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field
from typing import List, Optional
import os

from solar_conformal.conformal_prediction import predict_conformal_interval

app = FastAPI(
    title="SolarSaathi Conformal Prediction API",
    description="Inference API serving statistically calibrated prediction intervals for rooftop solar generation",
    version="1.0.0",
)

MODEL_PATH = os.getenv("CONFORMAL_MODEL_PATH", "conformal_output/solar_conformal_calibrator.joblib")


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


class ConformalIntervalResponse(BaseModel):
    point_forecast_kw: float = Field(..., description="Underlying point forecast from trained regressor")
    lower_bound_kw: float = Field(..., description="Statistically calibrated lower prediction bound")
    upper_bound_kw: float = Field(..., description="Statistically calibrated upper prediction bound")
    interval_width_kw: float = Field(..., description="Prediction interval width (upper - lower)")
    confidence_level: float = Field(..., description="Nominal confidence level (e.g. 0.90 for 90% coverage)")
    unit: str = "kW"
    guarantee_caveat: str = (
        "Prediction intervals provide empirical coverage guarantees under exchangeability. "
        "Severe distribution shifts (e.g. abrupt weather fronts) may temporarily alter coverage."
    )


class BatchConformalRequest(BaseModel):
    samples: List[SolarFeatureInput]


class BatchConformalResponse(BaseModel):
    forecasts: List[ConformalIntervalResponse]


@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "SolarSaathi Conformal Prediction"}


@app.post("/forecast/conformal", response_model=ConformalIntervalResponse)
def forecast_single_conformal(
    features: SolarFeatureInput,
    confidence_level: float = Query(0.90, ge=0.50, le=0.99, description="Nominal coverage probability"),
    adaptive: bool = Query(True, description="Whether to scale interval with daylight and expected generation"),
):
    """Generates a conformal prediction interval for a single time step."""
    try:
        data = features.dict()
        preds = predict_conformal_interval(
            data,
            confidence_level=confidence_level,
            adaptive=adaptive,
            model_path=MODEL_PATH,
        )
        res = preds[0]
        return ConformalIntervalResponse(
            point_forecast_kw=res["point_forecast_kw"],
            lower_bound_kw=res["lower_bound_kw"],
            upper_bound_kw=res["upper_bound_kw"],
            interval_width_kw=res["interval_width_kw"],
            confidence_level=res["confidence_level"],
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/forecast/conformal/batch", response_model=BatchConformalResponse)
def forecast_batch_conformal(
    payload: BatchConformalRequest,
    confidence_level: float = Query(0.90, ge=0.50, le=0.99, description="Nominal coverage probability"),
    adaptive: bool = Query(True, description="Whether to scale interval with daylight and expected generation"),
):
    """Generates conformal prediction intervals for a sequence of time steps (e.g. 24h horizon)."""
    try:
        items = [s.dict() for s in payload.samples]
        preds = predict_conformal_interval(
            items,
            confidence_level=confidence_level,
            adaptive=adaptive,
            model_path=MODEL_PATH,
        )
        responses = [
            ConformalIntervalResponse(
                point_forecast_kw=r["point_forecast_kw"],
                lower_bound_kw=r["lower_bound_kw"],
                upper_bound_kw=r["upper_bound_kw"],
                interval_width_kw=r["interval_width_kw"],
                confidence_level=r["confidence_level"],
            )
            for r in preds
        ]
        return BatchConformalResponse(forecasts=responses)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8004)
