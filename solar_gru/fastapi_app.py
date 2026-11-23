#!/usr/bin/env python3
"""SolarSaathi - FastAPI Service for GRU/LSTM Recurrent Solar Power Generation Forecasting
Exposes REST endpoints that consume sequential historical telemetry windows (e.g. past 24 hours)
to forecast future rooftop generation.
"""

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field
from typing import List, Optional
import os

from solar_gru.train_gru import predict_solar_recurrent

app = FastAPI(
    title="SolarSaathi GRU Solar Forecasting API",
    description="Inference API serving recurrent deep learning (GRU/LSTM) rooftop solar energy forecasts",
    version="1.0.0",
)

MODEL_DIR = os.getenv("GRU_MODEL_DIR", "gru_output")


class SolarStepInput(BaseModel):
    timestamp: Optional[str] = Field(None, description="ISO timestamp")
    generation_kw: Optional[float] = Field(0.0, description="Solar power generation in kW at this historical step", ge=0.0)
    ghi_w_m2: float = Field(..., description="Global Horizontal Irradiance in W/m^2", ge=0.0)
    dni_w_m2: Optional[float] = Field(0.0, description="Direct Normal Irradiance in W/m^2", ge=0.0)
    dhi_w_m2: Optional[float] = Field(0.0, description="Diffuse Horizontal Irradiance in W/m^2", ge=0.0)
    ambient_temp_c: float = Field(..., description="Ambient temperature in Celsius")
    module_temp_c: Optional[float] = Field(None, description="PV module temperature in Celsius")
    relative_humidity_pct: Optional[float] = Field(50.0, description="Relative humidity in percentage (0-100)", ge=0.0, le=100.0)
    cloud_cover_pct: Optional[float] = Field(0.0, description="Cloud cover percentage (0-100)", ge=0.0, le=100.0)


class RecurrentWindowRequest(BaseModel):
    history_window: List[SolarStepInput] = Field(
        ...,
        description="Sequential list of chronological historical steps (at least 24 consecutive hours)",
    )


class RecurrentForecastResponse(BaseModel):
    forecast_kw: float
    model_type: str = "GRU"
    lookback_window_size: int = 24
    unit: str = "kW"


@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "SolarSaathi GRU Forecasting"}


@app.post("/forecast/recurrent", response_model=RecurrentForecastResponse)
def forecast_recurrent(
    payload: RecurrentWindowRequest,
    rnn_type: str = Query("gru", enum=["gru", "lstm"], description="Recurrent architecture type"),
):
    """Predicts future rooftop solar generation (kW) using the past sequential window."""
    try:
        items = [s.dict() for s in payload.history_window]
        pred_kw = predict_solar_recurrent(items, model_dir=MODEL_DIR, rnn_type=rnn_type)
        return RecurrentForecastResponse(
            forecast_kw=pred_kw,
            model_type=rnn_type.upper(),
            lookback_window_size=len(items),
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8005)
