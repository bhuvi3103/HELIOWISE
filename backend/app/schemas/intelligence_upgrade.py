"""Pydantic Schemas for HelioWise Phase 2 Intelligence Upgrades"""

from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


# --- Weather Schemas ---
class WeatherCurrent(BaseModel):
    temperature_c: float
    relative_humidity_pct: float
    cloud_cover_pct: float
    wind_speed_kmh: float
    shortwave_irradiance_w_m2: float
    dni_w_m2: float
    dhi_w_m2: float
    is_day: int
    condition_text: str
    sunrise: str
    sunset: str


class WeatherHourlyItem(BaseModel):
    timestamp: str
    temperature_c: float
    relative_humidity_pct: float
    cloud_cover_pct: float
    wind_speed_kmh: float
    ghi_w_m2: float
    dni_w_m2: float
    dhi_w_m2: float
    is_day: int


class WeatherDailyItem(BaseModel):
    date: str
    temp_max_c: float
    temp_min_c: float
    condition: str
    estimated_peak_sun_hours: float


class WeatherResponse(BaseModel):
    status: str
    data_source: str
    latitude: float
    longitude: float
    current: WeatherCurrent
    hourly: List[WeatherHourlyItem]
    daily: List[WeatherDailyItem]


# --- Simulation Schemas ---
class SimulationRequest(BaseModel):
    installation_id: str
    scenario_name: str = "Custom Scenario"
    capacity_kw: float
    efficiency_pct: float
    degradation_pct: float = 0.0
    soiling_loss_pct: float = 3.0
    shading_loss_pct: float = 2.0
    temp_coefficient_pct: float = -0.38
    battery_capacity_kwh: float = 0.0
    save_scenario: bool = True


# --- Financial Schemas ---
class FinancialConfigRequest(BaseModel):
    installation_id: str
    electricity_tariff_per_kwh: Optional[float] = None
    feed_in_tariff_per_kwh: Optional[float] = None
    installation_cost: Optional[float] = None
    annual_om_cost: Optional[float] = None
    currency: Optional[str] = "INR"


# --- Battery Schemas ---
class BatteryConfigRequest(BaseModel):
    installation_id: str
    capacity_kwh: Optional[float] = None
    max_charge_power_kw: Optional[float] = None
    max_discharge_power_kw: Optional[float] = None
    min_soc_pct: Optional[float] = None
    max_soc_pct: Optional[float] = None


class BatteryOptimizationRequest(BaseModel):
    installation_id: str
    custom_capacity_kwh: Optional[float] = None
    custom_min_soc: Optional[float] = None
    custom_max_soc: Optional[float] = None


# --- Assistant Schemas ---
class AssistantChatRequest(BaseModel):
    installation_id: str
    message: str


# --- Installation Schemas ---
class InstallationCreateRequest(BaseModel):
    installation_id: str
    location_key: str
    location_name: str
    state: str
    latitude: float
    longitude: float
    elevation_m: float = 20.0
    capacity_kw: float
    tilt_deg: float = 12.0
    azimuth_deg: float = 180.0
    module_type: str = "Monocrystalline PERC"
    module_efficiency: float = 0.205
    inverter_capacity_kva: float = 10.0
    inverter_efficiency: float = 0.98
    system_loss_fraction: float = 0.14
    tracking_type: str = "Fixed"
