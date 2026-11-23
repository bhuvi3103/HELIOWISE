"""Pydantic Schemas for Solar Power Forecasting & Uncertainty Estimation"""

from typing import List, Optional
from pydantic import BaseModel, Field


class SolarFeatureInput(BaseModel):
    timestamp: Optional[str] = Field(None, description="ISO timestamp (e.g. 2026-11-02T13:00:00+05:30)")
    installation_id: Optional[str] = Field("INST_CHE_001", description="Installation ID")
    ghi_w_m2: float = Field(..., description="Global Horizontal Irradiance in W/m^2", ge=0.0)
    dni_w_m2: Optional[float] = Field(0.0, description="Direct Normal Irradiance in W/m^2", ge=0.0)
    dhi_w_m2: Optional[float] = Field(0.0, description="Diffuse Horizontal Irradiance in W/m^2", ge=0.0)
    ambient_temp_c: float = Field(..., description="Ambient temperature in Celsius")
    module_temp_c: Optional[float] = Field(None, description="PV module temperature in Celsius")
    relative_humidity_pct: Optional[float] = Field(50.0, description="Relative humidity (0-100%)", ge=0.0, le=100.0)
    cloud_cover_pct: Optional[float] = Field(0.0, description="Cloud cover percentage (0-100%)", ge=0.0, le=100.0)
    target_lag_24h: Optional[float] = Field(0.0, description="Observed generation 24h prior in kW", ge=0.0)
    target_lag_48h: Optional[float] = Field(0.0, description="Observed generation 48h prior in kW", ge=0.0)
    rolling_mean_24h: Optional[float] = Field(0.0, description="Rolling mean generation 24h in kW", ge=0.0)
    rolling_std_24h: Optional[float] = Field(0.0, description="Rolling standard deviation 24h in kW", ge=0.0)
    rolling_max_24h: Optional[float] = Field(0.0, description="Rolling peak generation 24h in kW", ge=0.0)


class SingleForecastResponse(BaseModel):
    timestamp: Optional[str]
    forecast_kw: float
    unit: str = "kW"
    model_used: str = "XGBoost Regressor"


class BatchForecastRequest(BaseModel):
    samples: List[SolarFeatureInput]


class BatchForecastResponse(BaseModel):
    total_samples: int
    forecasts: List[SingleForecastResponse]
    unit: str = "kW"


class UncertaintyForecastRequest(BaseModel):
    samples: List[SolarFeatureInput]
    confidence_level: float = Field(0.90, description="Nominal confidence level (e.g. 0.90 for P10-P90)", ge=0.50, le=0.99)
    adaptive: bool = Field(True, description="Enable heteroscedastic irradiance-scaled interval width")


class UncertaintyIntervalPoint(BaseModel):
    timestamp: Optional[str]
    point_forecast_kw: float
    lower_bound_p10_kw: float
    upper_bound_p90_kw: float
    interval_width_kw: float
    confidence_level: float
    crossing_violations_detected: bool = False


class UncertaintyForecastResponse(BaseModel):
    nominal_confidence: float
    method: str = "Split Conformal Prediction"
    total_predictions: int
    intervals: List[UncertaintyIntervalPoint]
    operational_guarantee: str = (
        "Conformal prediction guarantees finite-sample marginal coverage (e.g. >=90%) "
        "and is guaranteed free of quantile crossing violations."
    )


class PeriodDataPoint(BaseModel):
    timestamp: str = Field(..., description="ISO timestamp or date string")
    time_label: str = Field(..., description="Display label (e.g. '12:00' or 'Tue 24 Nov')")
    predicted_power_kw: float = Field(..., description="Predicted power in kW (hourly instant or daily peak)")
    predicted_energy_kwh: float = Field(..., description="Predicted energy generation in kWh")
    lower_bound_p10_kw: float = Field(..., description="Lower bound (P10) in kW (hourly) or kWh (daily)")
    upper_bound_p90_kw: float = Field(..., description="Upper bound (P90) in kW (hourly) or kWh (daily)")
    temperature_c: Optional[float] = Field(None, description="Temperature in Celsius")
    cloud_cover_percentage: Optional[float] = Field(None, description="Cloud cover percentage (0-100%)")
    irradiance_w_m2: Optional[float] = Field(None, description="GHI in W/m²")
    dni_w_m2: Optional[float] = Field(None, description="DNI in W/m²")
    is_day: Optional[int] = Field(None, description="Daylight indicator (1=day, 0=night)")
    condition: Optional[str] = Field(None, description="Weather condition description")
    data_source: Optional[str] = Field(None, description="Origin of weather and forecast telemetry")


class PeriodForecastSummary(BaseModel):
    total_energy_kwh: float = Field(..., description="Total predicted energy for the period in kWh")
    avg_daily_energy_kwh: Optional[float] = Field(None, description="Average daily energy generation in kWh")
    peak_power_kw: float = Field(..., description="Peak generation rate in kW")
    peak_timestamp: Optional[str] = Field(None, description="Timestamp or day of peak generation")
    min_power_kw: Optional[float] = Field(None, description="Minimum generation rate in kW")
    avg_daylight_power_kw: Optional[float] = Field(None, description="Average generation during daylight in kW")
    best_day: Optional[str] = Field(None, description="Date of highest production day")
    best_day_energy_kwh: Optional[float] = Field(None, description="Energy on best production day in kWh")
    lowest_day: Optional[str] = Field(None, description="Date of lowest production day")
    lowest_day_energy_kwh: Optional[float] = Field(None, description="Energy on lowest production day in kWh")
    production_trend: Optional[str] = Field(None, description="Period trend analysis text")
    lower_bound_total_kwh: float = Field(..., description="Aggregated P10 lower bound in kWh")
    upper_bound_total_kwh: float = Field(..., description="Aggregated P90 upper bound in kWh")
    confidence_level: float = Field(0.90, description="Nominal prediction interval coverage")


class PeriodForecastResponse(BaseModel):
    installation_id: str
    installation_name: str
    capacity_kw: float
    selected_range: str = Field(..., description="'24h', '7d', or '30d'")
    forecast_resolution: str = Field(..., description="'hourly' or 'daily'")
    start_timestamp: str
    end_timestamp: str
    generated_at: str
    data_source: str
    total_data_points: int
    data_points: List[PeriodDataPoint]
    summary: PeriodForecastSummary

