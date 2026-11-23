"""HelioWise Unified Backend - Core Settings & Configuration"""

import os
from pathlib import Path
from typing import List, Union
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


# Project root is two levels up from backend/app/core/config.py
ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent


class Settings(BaseSettings):
    APP_NAME: str = "HelioWise API"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = "development"
    DEBUG: bool = True
    PORT: int = 8000
    HOST: str = "0.0.0.0"

    # Database
    DATABASE_URL: str = Field(
        default="sqlite:///./heliowise.db",
        description="PostgreSQL or SQLite database connection URI",
    )

    # CORS
    CORS_ORIGINS: List[str] = [
        "http://localhost:8081",
        "http://localhost:19006",
        "http://localhost:3000",
        "http://127.0.0.1:8081",
        "*",
    ]

    # Primary ML Model Artifact Paths (resolved relative to workspace root)
    XGB_MODEL_PATH: str = str(ROOT_DIR / "xgboost_output" / "solar_xgboost_pipeline.joblib")
    CONFORMAL_MODEL_PATH: str = str(ROOT_DIR / "conformal_output" / "solar_conformal_calibrator.joblib")
    ANOMALY_MODEL_PATH: str = str(ROOT_DIR / "anomaly_output" / "solar_isolation_forest.joblib")
    RAMP_MODEL_PATH: str = str(ROOT_DIR / "ramp_output" / "solar_ramp_model.joblib")

    # Pilot Dataset Paths
    INSTALLATIONS_CSV_PATH: str = "/home/bhuvi/Downloads/pilot_installations.csv"
    TIMESTAMPS_CSV_PATH: str = "/home/bhuvi/Downloads/pilot_timestamps.csv"

    # External APIs
    OPEN_METEO_BASE_URL: str = "https://api.open-meteo.com/v1/forecast"

    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / "backend" / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
