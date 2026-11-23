"""HelioWise - Shared Solar Data Pipeline & Preprocessing Engine
=============================================================
Authoritative data loading, validation, feature engineering, and chronological splitting
shared across XGBoost training, Conformal Prediction calibration, and backend inference.

Strict Principles:
1. Never silently generate synthetic data: explicit opt-in required (allow_synthetic=True).
2. Explicit data provenance tracking (REAL_MEASUREMENTS vs SYNTHETIC_DEV_BENCHMARK).
3. Zero lookahead leakage: all lag and rolling features are shifted strictly by >= forecast_horizon.
4. Identical feature definitions, names, and column ordering across training and inference.
"""

import logging
from dataclasses import asdict, dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import numpy as np
import pandas as pd

logger = logging.getLogger("heliowise.data_pipeline")


class DataProvenance(str, Enum):
    REAL_MEASUREMENTS = "REAL_MEASUREMENTS"
    SYNTHETIC_DEV_BENCHMARK = "SYNTHETIC_DEV_BENCHMARK"


@dataclass
class DatasetMetadata:
    provenance: str
    is_synthetic: bool
    dataset_path: Optional[str]
    sample_count: int
    date_range_start: str
    date_range_end: str
    installation_id: Optional[str]
    rated_capacity_kw: float
    real_world_validation_pending: bool

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# Authoritative feature column ordering for 24-hour solar point forecasting
ORDERED_PREDICTOR_COLS: List[str] = [
    "ghi_w_m2",
    "dni_w_m2",
    "dhi_w_m2",
    "ambient_temp_c",
    "module_temp_c",
    "relative_humidity_pct",
    "cloud_cover_pct",
    "sin_hour",
    "cos_hour",
    "month",
    "day_of_year",
    "day_of_week",
    "is_daylight",
    "target_lag_24h",
    "target_lag_48h",
    "rolling_mean_24h",
    "rolling_std_24h",
    "rolling_max_24h",
]


def generate_physical_synthetic_benchmark(
    days: int = 90,
    freq: str = "1h",
    rated_capacity_kw: float = 5.0,
    random_seed: int = 42,
) -> pd.DataFrame:
    """Generates a physically grounded synthetic solar generation benchmark:
    - Diurnal solar elevation proxy
    - Seasonality factor (summer vs winter peak irradiance)
    - Cloud transmittance dynamics (beta distribution)
    - Ambient and cell module temperature derating (-0.4%/C above 25C)
    - Zero nighttime generation physics
    """
    np.random.seed(random_seed)
    end_date = datetime.now().replace(minute=0, second=0, microsecond=0)
    timestamps = pd.date_range(end=end_date, periods=days * 24, freq=freq)
    hour = timestamps.hour.values
    try:
        day_of_year = timestamps.day_of_year.values
    except AttributeError:
        day_of_year = timestamps.dayofyear.values

    daylight = (hour >= 6) & (hour <= 18)
    solar_elevation = np.zeros(len(timestamps), dtype=np.float64)
    solar_elevation[daylight] = np.sin((hour[daylight] - 6) / 12.0 * np.pi)

    seasonal_factor = 0.85 + 0.15 * np.cos((day_of_year - 172) / 365.0 * 2 * np.pi)
    clear_sky_ghi = solar_elevation * 1000.0 * seasonal_factor

    cloud_noise = np.random.beta(a=2, b=5, size=len(timestamps))
    cloud_cover_pct = np.clip(cloud_noise * 100.0, 0.0, 100.0)
    cloud_transmittance = 1.0 - 0.75 * (cloud_cover_pct / 100.0) ** 1.5

    ghi = clear_sky_ghi * cloud_transmittance
    dni = np.maximum(0.0, (ghi - 150.0 * (1 - cloud_transmittance)) * (solar_elevation > 0.1))
    dhi = np.maximum(0.0, ghi - dni * solar_elevation)

    ambient_temp = 24.0 + 8.0 * np.sin((hour - 9) / 24.0 * 2 * np.pi) + np.random.normal(0, 1.2, size=len(timestamps))
    relative_humidity = np.clip(85.0 - (ambient_temp - 20.0) * 2.5 + np.random.normal(0, 3.0, size=len(timestamps)), 20.0, 98.0)
    module_temp = ambient_temp + (ghi / 800.0) * 25.0

    temp_derate = 1.0 - 0.004 * np.maximum(0.0, module_temp - 25.0)
    ideal_gen = (ghi / 1000.0) * rated_capacity_kw * temp_derate
    generation_kw = np.maximum(0.0, np.round(ideal_gen * np.random.normal(1.0, 0.03, size=len(timestamps)), 3))
    generation_kw[~daylight] = 0.0

    return pd.DataFrame({
        "timestamp": timestamps,
        "ghi_w_m2": np.round(ghi, 2),
        "dni_w_m2": np.round(dni, 2),
        "dhi_w_m2": np.round(dhi, 2),
        "ambient_temp_c": np.round(ambient_temp, 2),
        "module_temp_c": np.round(module_temp, 2),
        "relative_humidity_pct": np.round(relative_humidity, 2),
        "cloud_cover_pct": np.round(cloud_cover_pct, 1),
        "generation_kw": generation_kw,
    })


def load_solar_dataset(
    data_path: Optional[str] = None,
    time_col: Optional[str] = None,
    target_col: Optional[str] = None,
    allow_synthetic: bool = False,
    synthetic_days: int = 90,
    rated_capacity_kw: float = 5.0,
    installation_id: Optional[str] = None,
) -> Tuple[pd.DataFrame, str, str, DatasetMetadata]:
    """Authoritative dataset loader enforcing zero silent synthetic fallbacks.

    Args:
        data_path: Path to real solar telemetry CSV.
        time_col: Name of datetime/timestamp column.
        target_col: Name of generation target column.
        allow_synthetic: Explicit permission to use synthetic benchmark for dev/testing.
        synthetic_days: Duration of synthetic benchmark in days.
        rated_capacity_kw: Rated PV capacity in kW.
        installation_id: Associated installation identifier.

    Raises:
        FileNotFoundError: If real dataset path is missing and allow_synthetic=False.
    """
    if data_path and Path(data_path).exists():
        logger.info(f"Loading real solar telemetry from: '{data_path}'")
        df = pd.read_csv(data_path)
        provenance = DataProvenance.REAL_MEASUREMENTS
        is_synthetic = False
        val_pending = False
    elif allow_synthetic:
        logger.warning(
            f"[DATA PROVENANCE: SYNTHETIC] Real solar dataset not found at '{data_path}'. "
            f"Using explicitly authorized synthetic benchmark ({synthetic_days} days, {rated_capacity_kw} kW). "
            f"Real-world model accuracy verification remains PENDING."
        )
        df = generate_physical_synthetic_benchmark(
            days=synthetic_days,
            rated_capacity_kw=rated_capacity_kw,
        )
        provenance = DataProvenance.SYNTHETIC_DEV_BENCHMARK
        is_synthetic = True
        val_pending = True
    else:
        raise FileNotFoundError(
            f"Dataset file '{data_path}' was not found on disk. "
            f"Real historical solar generation data is unavailable. "
            f"To run tests or model training in simulated development mode, pass allow_synthetic=True explicitly."
        )

    # 1. Detect or verify timestamp column
    if time_col is None or time_col not in df.columns:
        possible_time_cols = ["timestamp", "datetime", "date", "time", "Date", "Timestamp"]
        found_time = next((c for c in possible_time_cols if c in df.columns), None)
        if not found_time:
            for col in df.columns:
                try:
                    pd.to_datetime(df[col].iloc[:5])
                    found_time = col
                    break
                except Exception:
                    continue
        if not found_time:
            raise ValueError(f"Could not automatically detect timestamp column in: {df.columns.tolist()}")
        time_col = found_time

    # 2. Detect or verify target generation column
    if target_col is None or target_col not in df.columns:
        possible_targets = [
            "generation_kw", "solar_generation", "power_kw", "actual_generation",
            "generation", "power", "solar_power", "pv_power"
        ]
        found_target = next((c for c in possible_targets if c in df.columns), None)
        if not found_target:
            num_cols = df.select_dtypes(include=[np.number]).columns.tolist()
            if num_cols:
                found_target = num_cols[-1]
            else:
                raise ValueError("No numeric solar generation target column found.")
        target_col = found_target

    # 3. Clean datetime, remove duplicates, and sort chronologically
    df[time_col] = pd.to_datetime(df[time_col], errors="coerce")
    df = df.dropna(subset=[time_col, target_col]).sort_values(by=time_col).reset_index(drop=True)
    df = df.drop_duplicates(subset=[time_col], keep="last").reset_index(drop=True)

    metadata = DatasetMetadata(
        provenance=provenance.value,
        is_synthetic=is_synthetic,
        dataset_path=str(data_path) if data_path else None,
        sample_count=len(df),
        date_range_start=str(df[time_col].iloc[0]),
        date_range_end=str(df[time_col].iloc[-1]),
        installation_id=installation_id,
        rated_capacity_kw=rated_capacity_kw,
        real_world_validation_pending=val_pending,
    )

    return df, time_col, target_col, metadata


def engineer_solar_features(
    df: pd.DataFrame,
    time_col: str,
    target_col: str,
    forecast_horizon: int = 24,
) -> Tuple[pd.DataFrame, List[str], List[str], List[str]]:
    """Derives authoritative solar features strictly without lookahead leakage.

    Guarantees:
    - Target generation clipping: [0, inf)
    - Cell temperature estimation if module_temp_c is unobserved:
      T_mod = T_amb + (GHI / 800) * 25.0
    - Cyclic solar time: sin_hour, cos_hour, month, day_of_year, day_of_week
    - Daylight indicator (6:00 to 18:00 proxy)
    - Autoregressive lag features strictly shifted by >= forecast_horizon
    - Rolling statistics strictly computed over shifted history (past information only)
    """
    cleaned = df.copy()

    # Datetime handling
    cleaned[time_col] = pd.to_datetime(cleaned[time_col], errors="coerce")
    cleaned = cleaned.dropna(subset=[time_col]).sort_values(by=time_col).reset_index(drop=True)
    cleaned = cleaned.drop_duplicates(subset=[time_col], keep="last").reset_index(drop=True)

    # Clean target
    cleaned[target_col] = pd.to_numeric(cleaned[target_col], errors="coerce").ffill().bfill().clip(lower=0.0)

    # Clean solar and weather features
    candidate_weather = [
        "ghi_w_m2", "dni_w_m2", "dhi_w_m2", "ambient_temp_c",
        "module_temp_c", "relative_humidity_pct", "cloud_cover_pct"
    ]
    for col in candidate_weather:
        if col in cleaned.columns:
            cleaned[col] = pd.to_numeric(cleaned[col], errors="coerce").ffill().bfill()
            if col in ("ghi_w_m2", "dni_w_m2", "dhi_w_m2", "cloud_cover_pct", "relative_humidity_pct"):
                cleaned[col] = cleaned[col].clip(lower=0.0)

    # Cell module temperature derivation if missing
    if "module_temp_c" not in cleaned.columns or cleaned["module_temp_c"].isna().any():
        if "ambient_temp_c" in cleaned.columns and "ghi_w_m2" in cleaned.columns:
            cleaned["module_temp_c"] = cleaned["ambient_temp_c"] + (cleaned["ghi_w_m2"] / 800.0) * 25.0
        else:
            cleaned["module_temp_c"] = 28.0

    # Ensure other optional weather columns exist with physically sound defaults
    if "dni_w_m2" not in cleaned.columns:
        cleaned["dni_w_m2"] = 0.0
    if "dhi_w_m2" not in cleaned.columns:
        cleaned["dhi_w_m2"] = 0.0
    if "relative_humidity_pct" not in cleaned.columns:
        cleaned["relative_humidity_pct"] = 50.0
    if "cloud_cover_pct" not in cleaned.columns:
        cleaned["cloud_cover_pct"] = 0.0

    # Time-based feature derivations
    hours = cleaned[time_col].dt.hour
    months = cleaned[time_col].dt.month
    try:
        day_of_year = cleaned[time_col].dt.day_of_year
    except AttributeError:
        day_of_year = cleaned[time_col].dt.dayofyear
    try:
        day_of_week = cleaned[time_col].dt.day_of_week
    except AttributeError:
        day_of_week = cleaned[time_col].dt.dayofweek

    cleaned["sin_hour"] = np.round(np.sin(2 * np.pi * hours / 24.0), 4)
    cleaned["cos_hour"] = np.round(np.cos(2 * np.pi * hours / 24.0), 4)
    cleaned["month"] = months
    cleaned["day_of_year"] = day_of_year
    cleaned["day_of_week"] = day_of_week
    cleaned["is_daylight"] = ((hours >= 6) & (hours <= 18)).astype(int)

    # Leakage-Free Autoregressive Lags & Rolling Statistics
    # Only historical values shifted by >= forecast_horizon are allowed
    lag1_col = f"target_lag_{forecast_horizon}h"
    lag2_col = f"target_lag_{forecast_horizon + 24}h"

    if len(cleaned) > (forecast_horizon + 48):
        past_target = cleaned[target_col].shift(forecast_horizon)
        cleaned[lag1_col] = past_target
        cleaned[lag2_col] = cleaned[target_col].shift(forecast_horizon + 24)

        cleaned["rolling_mean_24h"] = np.round(past_target.rolling(window=24, min_periods=1).mean(), 4)
        cleaned["rolling_std_24h"] = np.round(past_target.rolling(window=24, min_periods=1).std().fillna(0.0), 4)
        cleaned["rolling_max_24h"] = np.round(past_target.rolling(window=24, min_periods=1).max(), 4)

        # Drop rows with NaNs resulting from chronological shifting
        cleaned = cleaned.dropna().reset_index(drop=True)
    else:
        # Fallback for short sample series
        cleaned[lag1_col] = 0.0
        cleaned[lag2_col] = 0.0
        cleaned["rolling_mean_24h"] = 0.0
        cleaned["rolling_std_24h"] = 0.0
        cleaned["rolling_max_24h"] = 0.0

    numeric_features = [c for c in ORDERED_PREDICTOR_COLS if c in cleaned.columns]
    categorical_features: List[str] = []
    feature_cols = numeric_features + categorical_features

    return cleaned, feature_cols, numeric_features, categorical_features


def chronological_three_way_split(
    df: pd.DataFrame,
    train_ratio: float = 0.60,
    cal_ratio: float = 0.20,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Strictly chronological 3-way partition (Train, Calibration, Test) with ZERO lookahead leakage."""
    n = len(df)
    train_end = int(n * train_ratio)
    cal_end = train_end + int(n * cal_ratio)

    train_df = df.iloc[:train_end].copy().reset_index(drop=True)
    cal_df = df.iloc[train_end:cal_end].copy().reset_index(drop=True)
    test_df = df.iloc[cal_end:].copy().reset_index(drop=True)

    logger.info(
        f"Chronological 3-Way Split: Train={len(train_df)}, "
        f"Calibration={len(cal_df)}, Test={len(test_df)}"
    )
    return train_df, cal_df, test_df
