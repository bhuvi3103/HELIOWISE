"""HelioWise API - Weather Data Ingestion & Forecasts"""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.models.installation import Installation
from backend.app.services.weather_service import fetch_open_meteo_solar_forecast
from backend.app.schemas.intelligence_upgrade import WeatherResponse

router = APIRouter(prefix="/weather", tags=["Weather"])


@router.get("/coordinates", response_model=WeatherResponse)
async def get_weather_by_coordinates(
    latitude: float = Query(..., description="GPS Latitude"),
    longitude: float = Query(..., description="GPS Longitude"),
    horizon_hours: int = Query(48, description="Forecast horizon in hours"),
):
    """Retrieves real-time weather and solar irradiance for the user's detected GPS coordinates."""
    weather_data = await fetch_open_meteo_solar_forecast(latitude, longitude, horizon_hours=horizon_hours)
    return weather_data


@router.get("/{installation_id}", response_model=WeatherResponse)
async def get_weather_forecast(installation_id: str, db: Session = Depends(get_db)):
    """Retrieves real-time weather, solar irradiance, and 7-day outlook for the specified installation."""
    inst = db.query(Installation).filter(Installation.installation_id == installation_id).first()
    if not inst:
        raise HTTPException(status_code=404, detail=f"Installation '{installation_id}' not found")

    weather_data = await fetch_open_meteo_solar_forecast(inst.latitude, inst.longitude, horizon_hours=48)
    return weather_data
