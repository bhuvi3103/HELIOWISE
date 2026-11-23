"""HelioWise ML Engine - Conformal Prediction Uncertainty Service"""

import logging
from typing import List, Dict, Any, Union
import numpy as np
import pandas as pd

from backend.app.ml_engine.model_loader import model_registry
from solar_conformal.conformal_prediction import SolarConformalCalibrator

logger = logging.getLogger("heliowise.uncertainty")


def run_uncertainty_forecast(
    input_data: Union[Dict[str, Any], List[Dict[str, Any]], pd.DataFrame],
    confidence_level: float = 0.90,
    adaptive: bool = True,
) -> List[Dict[str, Any]]:
    """Generates mathematically guaranteed [lower, upper] prediction intervals."""
    if not model_registry.status["conformal_uncertainty"]["loaded"] or model_registry.conformal_bundle is None:
        raise RuntimeError("Conformal uncertainty model is not loaded or currently unavailable.")

    bundle_data = model_registry.conformal_bundle
    state = bundle_data["calibrator_state"]

    calibrator = SolarConformalCalibrator(
        preprocessor=state["preprocessor"],
        base_model=state["base_model"],
        feature_cols=state["feature_cols"],
        numeric_features=state["numeric_features"],
        categorical_features=state["categorical_features"],
        target_col=state["target_col"],
        capacity_kw=state["capacity_kw"],
    )
    calibrator.cal_residuals = state["cal_residuals"]
    calibrator.cal_normalized_residuals = state["cal_normalized_residuals"]
    calibrator.n_cal = state["n_cal"]

    meta = bundle_data["metadata"]
    expected_cols = meta["numeric_features"] + meta["categorical_features"]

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

    # Physical temperature estimation
    if "module_temp_c" not in df_input.columns or df_input["module_temp_c"].isna().any():
        if "ambient_temp_c" in df_input.columns and "ghi_w_m2" in df_input.columns:
            df_input["module_temp_c"] = df_input["ambient_temp_c"] + (df_input["ghi_w_m2"] / 800.0) * 25.0
        else:
            df_input["module_temp_c"] = 28.0

    # Cyclic time features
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
        if "is_daylight" in expected_cols and "is_daylight" not in df_input.columns:
            df_input["is_daylight"] = ((ts.dt.hour >= 6) & (ts.dt.hour <= 18)).astype(int)

    # Impute missing lag or rolling statistics safely with 0.0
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

    pts, lows, highs = calibrator.predict_intervals(
        df_input, confidence_level=confidence_level, adaptive=adaptive
    )

    results = []
    for p, l, u in zip(pts, lows, highs):
        p_val, l_val, u_val = round(float(p), 4), round(float(l), 4), round(float(u), 4)
        results.append({
            "point_forecast_kw": p_val,
            "lower_bound_p10_kw": l_val,
            "upper_bound_p90_kw": u_val,
            "interval_width_kw": round(u_val - l_val, 4),
            "confidence_level": confidence_level,
            "crossing_violations_detected": bool(l_val > u_val),
        })

    return results
