"""Pydantic Schemas for Solar Installations"""

from typing import Optional, List
from pydantic import BaseModel, Field, ConfigDict


class InstallationBase(BaseModel):
    installation_id: str = Field(..., json_schema_extra={"example": "INST_CHE_001"})
    location_key: str = Field(..., json_schema_extra={"example": "chennai"})
    location_name: str = Field(..., json_schema_extra={"example": "Chennai"})
    state: str = Field(..., json_schema_extra={"example": "Tamil Nadu"})
    latitude: float = Field(..., json_schema_extra={"example": 13.0569})
    longitude: float = Field(..., json_schema_extra={"example": 80.2721})
    elevation_m: float = Field(..., json_schema_extra={"example": 6.8})
    capacity_kw: float = Field(..., json_schema_extra={"example": 10.0})
    tilt_deg: float = Field(..., json_schema_extra={"example": 14.9})
    azimuth_deg: float = Field(..., json_schema_extra={"example": 172.0})
    module_type: str = Field(..., json_schema_extra={"example": "Polycrystalline"})
    module_efficiency: float = Field(..., json_schema_extra={"example": 0.211})
    inverter_capacity_kva: float = Field(..., json_schema_extra={"example": 8.85})
    inverter_efficiency: float = Field(..., json_schema_extra={"example": 0.97})
    system_loss_fraction: float = Field(..., json_schema_extra={"example": 0.14})
    tracking_type: str = Field("Fixed", json_schema_extra={"example": "Fixed"})
    commissioning_date: Optional[str] = Field(None, json_schema_extra={"example": "2023-07-20"})


class InstallationResponse(InstallationBase):
    model_config = ConfigDict(from_attributes=True)


class InstallationListResponse(BaseModel):
    total: int
    installations: List[InstallationResponse]
