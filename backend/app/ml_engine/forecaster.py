"""HelioWise ML Engine - XGBoost Solar Generation Forecaster Service"""

import logging
from typing import List, Dict, Any, Union
import numpy as np
import pandas as pd

from backend.app.ml_engine.model_loader import model_registry

logger = logging.getLogger("heliowise.forecaster")


def run_point_forecast(
    input_data: Union[Dict[str, Any], List[Dict[str, Any]], pd.DataFrame],
) -> List[float]:
    """Generates point solar generation forecasts (kW) using the pre-loaded XGBoost model."""
    if not model_registry.status["xgboost_forecaster"]["loaded"] or model_registry.xgb_bundle is None:
        raise RuntimeError("XGBoost forecasting model is not loaded or currently unavailable.")

    bundle = model_registry.xgb_bundle["pipeline_bundle"]
    preprocessor = bundle["preprocessor"]
    model = bundle["model"]
    expected_cols = bundle["numeric_features"] + bundle["categorical_features"]

    if isinstance(input_data, dict):
        df_input = pd.DataFrame([input_data])
    elif isinstance(input_data, list):
        df_input = pd.DataFrame(input_data)
    elif isinstance(input_data, pd.DataFrame):
        df_input = input_data.copy()
    else:
        raise ValueError("input_data must be a dict, list of dicts, or pandas DataFrame.")

    # Map temperature_c alias if needed
    if "ambient_temp_c" not in df_input.columns and "temperature_c" in df_input.columns:
        df_input["ambient_temp_c"] = df_input["temperature_c"]
    elif "ambient_temp_c" not in df_input.columns:
        df_input["ambient_temp_c"] = 28.0

    # 1. Physical temperature estimation if missing
    if "module_temp_c" not in df_input.columns or df_input["module_temp_c"].isna().any():
        if "ambient_temp_c" in df_input.columns and "ghi_w_m2" in df_input.columns:
            df_input["module_temp_c"] = df_input["ambient_temp_c"] + (df_input["ghi_w_m2"] / 800.0) * 25.0
        else:
            df_input["module_temp_c"] = 28.0

    # 2. Time-based cyclic and seasonal feature derivations
    if "timestamp" in df_input.columns:
        ts = pd.to_datetime(df_input["timestamp"], errors="coerce")
        if "sin_hour" in expected_cols and "sin_hour" not in df_input.columns:
            df_input["sin_hour"] = np.round(np.sin(2 * np.pi * ts.dt.hour / 24.0), 4)
        if "cos_hour" in expected_cols and "cos_hour" not in df_input.columns:
            df_input["cos_hour"] = np.round(np.cos(2 * np.pi * ts.dt.hour / 24.0), 4)
        if "month" in expected_cols and "month" not in df_input.columns:
            df_input["month"] = ts.dt.month
        if "day_of_year" in expected_cols and "day_of_year" not in df_input.columns:
            try:
                df_input["day_of_year"] = ts.dt.day_of_year
            except AttributeError:
                df_input["day_of_year"] = ts.dt.dayofyear
        if "day_of_week" in expected_cols and "day_of_week" not in df_input.columns:
            try:
                df_input["day_of_week"] = ts.dt.day_of_week
            except AttributeError:
                df_input["day_of_week"] = ts.dt.dayofweek
        if "is_daylight" in expected_cols and "is_daylight" not in df_input.columns:
            df_input["is_daylight"] = ((ts.dt.hour >= 6) & (ts.dt.hour <= 18)).astype(int)

    # 3. Safe fallback for lag and rolling statistics
    for col in expected_cols:
        if col not in df_input.columns:
            if any(k in col for k in ("lag", "rolling")):
                df_input[col] = 0.0
            elif col in ("relative_humidity_pct", "humidity"):
                df_input[col] = 50.0
            elif col in ("cloud_cover_pct", "clouds"):
                df_input[col] = 0.0
            elif col in ("dni_w_m2", "dhi_w_m2"):
                df_input[col] = 0.0
            else:
                raise ValueError(f"Missing required predictor column: '{col}'")

    X_trans = preprocessor.transform(df_input[expected_cols])
    raw_preds = model.predict(X_trans)
    clean_preds = np.clip(raw_preds, a_min=0.0, a_max=None)
    return [round(float(p), 4) for p in clean_preds]
