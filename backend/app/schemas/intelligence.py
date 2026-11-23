"""Pydantic Schemas for Operational Risk Intelligence & Model Status"""

from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


# -------------------------------------------------------------
# 1. Anomaly Detection Schemas
# -------------------------------------------------------------
class AnomalyTelemetryInput(BaseModel):
    timestamp: Optional[str] = Field(None, description="ISO timestamp")
    installation_id: Optional[str] = Field("INST_CHE_001", description="Installation ID")
    generation_kw: float = Field(..., description="Observed generation in kW", ge=0.0)
    ghi_w_m2: float = Field(..., description="Global Horizontal Irradiance in W/m^2", ge=0.0)
    dni_w_m2: Optional[float] = Field(0.0, description="Direct Normal Irradiance in W/m^2", ge=0.0)
    dhi_w_m2: Optional[float] = Field(0.0, description="Diffuse Horizontal Irradiance in W/m^2", ge=0.0)
    ambient_temp_c: float = Field(..., description="Ambient temperature in Celsius")
    module_temp_c: Optional[float] = Field(None, description="PV module temperature in Celsius")
    relative_humidity_pct: Optional[float] = Field(50.0, description="Relative humidity in percentage (0-100)")
    cloud_cover_pct: Optional[float] = Field(0.0, description="Cloud cover percentage (0-100)")


class AnomalyCheckResponse(BaseModel):
    is_anomaly: bool
    anomaly_score: float = Field(..., description="Normalized score 0.0 (normal) to 1.0 (highly anomalous)")
    severity: str        # "normal" | "low" | "medium" | "high"
    explanation: str
    interpretation_caveat: str = (
        "Statistical anomaly detected; denotes unusual operational pattern, "
        "not a confirmed equipment or inverter hardware failure."
    )


# -------------------------------------------------------------
# 2. Ramp Early Warning Schemas
# -------------------------------------------------------------
class RampTelemetryInput(BaseModel):
    timestamp: Optional[str] = Field(None, description="ISO timestamp")
    installation_id: Optional[str] = Field("INST_CHE_001", description="Installation ID")
    generation_kw: float = Field(..., description="Current observed generation in kW", ge=0.0)
    ghi_w_m2: float = Field(..., description="Global Horizontal Irradiance in W/m^2", ge=0.0)
    dni_w_m2: Optional[float] = Field(0.0, description="Direct Normal Irradiance in W/m^2", ge=0.0)
    dhi_w_m2: Optional[float] = Field(0.0, description="Diffuse Horizontal Irradiance in W/m^2", ge=0.0)
    ambient_temp_c: float = Field(..., description="Ambient temperature in Celsius")
    module_temp_c: Optional[float] = Field(None, description="PV module temperature in Celsius")
    relative_humidity_pct: Optional[float] = Field(50.0, description="Relative humidity in percentage (0-100)")
    cloud_cover_pct: Optional[float] = Field(0.0, description="Cloud cover percentage (0-100)")


class RampAlertResponse(BaseModel):
    down_ramp_alert: bool
    down_ramp_probability: float
    decision_threshold: float
    severity: str       # "HIGH" | "MODERATE" | "NONE"
    forecast_horizon_hours: int
    warning_lead_time: str
    description: str
    operational_caveat: str = (
        "Ramp alerts predict sudden meteorological/solar fuel fluctuations (e.g. cloud occlusion); "
        "they do not denote confirmed hardware failure or inverter tripping."
    )


# -------------------------------------------------------------
# 3. Model Availability & Status Schemas
# -------------------------------------------------------------
class SingleModelStatus(BaseModel):
    loaded: bool
    artifact_path: str
    model_type: str
    error: Optional[str] = None
    evaluation_summary: Optional[Dict[str, Any]] = None


class ModelsStatusResponse(BaseModel):
    total_models: int
    all_models_operational: bool
    models: Dict[str, SingleModelStatus]
