"""HelioWise Service - Weather Telemetry & Solar Irradiance Integration
=====================================================================
Fetches real-time numerical weather predictions from Open-Meteo for installation
coordinates (Puducherry, Chennai, or custom). Includes resilient fallback synthesis
when offline or in demo mode.
"""

import logging
import math
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional
import httpx

from backend.app.core.config import settings

logger = logging.getLogger("heliowise.weather_service")


def _generate_synthetic_weather(lat: float, lon: float, horizon_hours: int = 48) -> Dict[str, Any]:
    """Provides high-fidelity, physically consistent solar weather when external API is unreachable."""
    now = datetime.now(timezone.utc)
    hourly = []
    
    for h in range(horizon_hours):
        dt = now + timedelta(hours=h)
        # Solar noon approximation around 12:30 IST (07:00 UTC)
        hour_local = (dt.hour + 5.5) % 24
        solar_elevation = math.sin(math.pi * max(0.0, min(1.0, (hour_local - 6.0) / 12.0))) if 6.0 <= hour_local <= 18.0 else 0.0
        
        # Diurnal temperature cycle
        temp = 24.0 + 8.0 * math.sin(math.pi * max(0.0, (hour_local - 8.0) / 16.0))
        cloud = 15.0 + 10.0 * math.cos(h / 6.0)
        cloud = max(0.0, min(100.0, cloud))
        
        ghi = round(solar_elevation * 950.0 * (1.0 - 0.7 * (cloud / 100.0)), 1)
        dni = round(solar_elevation * 850.0 * (1.0 - 0.85 * (cloud / 100.0)), 1)
        dhi = round(ghi * 0.25 + (ghi * 0.5 * (cloud / 100.0)), 1)
        
        hourly.append({
            "timestamp": dt.strftime("%Y-%m-%dT%H:00:00+05:30"),
            "temperature_c": round(temp, 1),
            "relative_humidity_pct": round(65.0 - (temp - 24.0) * 2.5, 1),
            "cloud_cover_pct": round(cloud, 1),
            "wind_speed_kmh": round(12.0 + 4.0 * math.sin(h / 4.0), 1),
            "ghi_w_m2": max(0.0, ghi),
            "dni_w_m2": max(0.0, dni),
            "dhi_w_m2": max(0.0, dhi),
            "is_day": 1 if 6.0 <= hour_local <= 18.0 else 0,
        })
        
    curr = hourly[0]
    return {
        "status": "success",
        "data_source": "HelioWise Solar Synthesizer (Demo Fallback)",
        "latitude": lat,
        "longitude": lon,
        "current": {
            "temperature_c": curr["temperature_c"],
            "relative_humidity_pct": curr["relative_humidity_pct"],
            "cloud_cover_pct": curr["cloud_cover_pct"],
            "wind_speed_kmh": curr["wind_speed_kmh"],
            "shortwave_irradiance_w_m2": curr["ghi_w_m2"],
            "dni_w_m2": curr["dni_w_m2"],
            "dhi_w_m2": curr["dhi_w_m2"],
            "is_day": curr["is_day"],
            "condition_text": "Partly Cloudy" if curr["cloud_cover_pct"] > 30 else "Clear Sunny",
            "sunrise": "06:05 AM",
            "sunset": "06:18 PM",
        },
        "hourly": hourly,
        "daily": [
            {
                "date": (now + timedelta(days=d)).strftime("%Y-%m-%d"),
                "temp_max_c": 33.5,
                "temp_min_c": 24.0,
                "condition": "Sunny / Clear" if d % 2 == 0 else "Partly Cloudy",
                "estimated_peak_sun_hours": 5.4,
            }
            for d in range(7)
        ],
    }


async def fetch_open_meteo_solar_forecast(
    latitude: float,
    longitude: float,
    horizon_hours: int = 48,
) -> Dict[str, Any]:
    """Fetches real-time numerical weather predictions from Open-Meteo.
    Returns complete current, hourly, and daily weather payload.
    """
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "current": [
            "temperature_2m",
            "relative_humidity_2m",
            "cloud_cover",
            "wind_speed_10m",
            "shortwave_radiation",
            "is_day",
        ],
        "hourly": [
            "temperature_2m",
            "relative_humidity_2m",
            "cloud_cover",
            "direct_normal_irradiance",
            "diffuse_radiation",
            "shortwave_radiation",
            "wind_speed_10m",
        ],
        "daily": [
            "sunrise",
            "sunset",
            "temperature_2m_max",
            "temperature_2m_min",
            "shortwave_radiation_sum",
        ],
        "forecast_days": min(7, max(2, (horizon_hours // 24) + 1)),
        "timezone": "Asia/Kolkata",
    }

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(settings.OPEN_METEO_BASE_URL, params=params)
            if response.status_code == 200:
                data = response.json()
                curr_data = data.get("current", {})
                hourly_data = data.get("hourly", {})
                daily_data = data.get("daily", {})

                times = hourly_data.get("time", [])[:horizon_hours]
                ghi_list = hourly_data.get("shortwave_radiation", [])[:horizon_hours]
                dni_list = hourly_data.get("direct_normal_irradiance", [])[:horizon_hours]
                dhi_list = hourly_data.get("diffuse_radiation", [])[:horizon_hours]
                temp_list = hourly_data.get("temperature_2m", [])[:horizon_hours]
                hum_list = hourly_data.get("relative_humidity_2m", [])[:horizon_hours]
                clouds_list = hourly_data.get("cloud_cover", [])[:horizon_hours]
                wind_list = hourly_data.get("wind_speed_10m", [])[:horizon_hours]

                samples = []
                for i in range(len(times)):
                    samples.append({
                        "timestamp": times[i],
                        "temperature_c": float(temp_list[i]) if i < len(temp_list) else 25.0,
                        "relative_humidity_pct": float(hum_list[i]) if i < len(hum_list) else 50.0,
                        "cloud_cover_pct": float(clouds_list[i]) if i < len(clouds_list) else 0.0,
                        "wind_speed_kmh": float(wind_list[i]) if i < len(wind_list) else 10.0,
                        "ghi_w_m2": float(ghi_list[i]) if i < len(ghi_list) else 0.0,
                        "dni_w_m2": float(dni_list[i]) if i < len(dni_list) else 0.0,
                        "dhi_w_m2": float(dhi_list[i]) if i < len(dhi_list) else 0.0,
                        "is_day": 1 if float(ghi_list[i]) > 5.0 else 0,
                    })

                sunrises = daily_data.get("sunrise", ["06:05"])
                sunsets = daily_data.get("sunset", ["18:15"])
                t_max = daily_data.get("temperature_2m_max", [32.0])
                t_min = daily_data.get("temperature_2m_min", [24.0])
                rad_sum = daily_data.get("shortwave_radiation_sum", [18.0])

                daily_items = []
                for d_idx, d_time in enumerate(daily_data.get("time", [])):
                    daily_items.append({
                        "date": d_time,
                        "temp_max_c": float(t_max[d_idx]) if d_idx < len(t_max) else 32.0,
                        "temp_min_c": float(t_min[d_idx]) if d_idx < len(t_min) else 24.0,
                        "condition": "Clear / High Yield" if (float(rad_sum[d_idx]) if d_idx < len(rad_sum) else 20.0) > 18.0 else "Partly Cloudy",
                        "estimated_peak_sun_hours": round((float(rad_sum[d_idx]) if d_idx < len(rad_sum) else 20.0) / 3.6, 1),
                    })

                cloud_val = float(curr_data.get("cloud_cover", 20.0))
                return {
                    "status": "success",
                    "data_source": "Open-Meteo NWP (Real-time)",
                    "latitude": latitude,
                    "longitude": longitude,
                    "current": {
                        "temperature_c": float(curr_data.get("temperature_2m", 28.0)),
                        "relative_humidity_pct": float(curr_data.get("relative_humidity_2m", 58.0)),
                        "cloud_cover_pct": cloud_val,
                        "wind_speed_kmh": float(curr_data.get("wind_speed_10m", 12.0)),
                        "shortwave_irradiance_w_m2": float(curr_data.get("shortwave_radiation", 650.0)),
                        "dni_w_m2": float(dni_list[0]) if dni_list else 550.0,
                        "dhi_w_m2": float(dhi_list[0]) if dhi_list else 120.0,
                        "is_day": int(curr_data.get("is_day", 1)),
                        "condition_text": "Overcast" if cloud_val > 70 else ("Partly Cloudy" if cloud_val > 25 else "Sunny"),
                        "sunrise": sunrises[0][-5:] if sunrises else "06:05",
                        "sunset": sunsets[0][-5:] if sunsets else "18:15",
                    },
                    "hourly": samples,
                    "daily": daily_items,
                }
            else:
                logger.warning(f"Open-Meteo returned HTTP {response.status_code}")
                return _generate_synthetic_weather(latitude, longitude, horizon_hours)
    except Exception as e:
        logger.warning(f"External weather fetch error: {e}. Utilizing fallback synthesizer.")
        return _generate_synthetic_weather(latitude, longitude, horizon_hours)
