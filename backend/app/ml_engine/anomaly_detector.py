"""HelioWise ML Engine - Isolation Forest Anomaly Detection Service"""

import logging
from typing import List, Dict, Any, Union
import numpy as np
import pandas as pd

from backend.app.ml_engine.model_loader import model_registry

logger = logging.getLogger("heliowise.anomaly")


def run_anomaly_detection(
    input_data: Union[Dict[str, Any], List[Dict[str, Any]], pd.DataFrame],
) -> List[Dict[str, Any]]:
    """Evaluates telemetry for statistical operational anomalies."""
    if not model_registry.status["isolation_forest_anomaly"]["loaded"] or model_registry.anomaly_bundle is None:
        raise RuntimeError("Anomaly detection model is not loaded or currently unavailable.")

    bundle = model_registry.anomaly_bundle
    model = bundle["model"]
    scaler = bundle["scaler"]
    feature_cols = bundle["feature_cols"]

    if isinstance(input_data, dict):
        df_input = pd.DataFrame([input_data])
    elif isinstance(input_data, list):
        df_input = pd.DataFrame(input_data)
    elif isinstance(input_data, pd.DataFrame):
        df_input = input_data.copy()
    else:
        raise ValueError("input_data must be a dict, list of dicts, or pandas DataFrame.")

    # Time-based features if timestamp is provided
    if "timestamp" in df_input.columns:
        ts = pd.to_datetime(df_input["timestamp"], errors="coerce")
        if "sin_hour" in feature_cols and "sin_hour" not in df_input.columns:
            df_input["sin_hour"] = np.round(np.sin(2 * np.pi * ts.dt.hour / 24.0), 4)
        if "cos_hour" in feature_cols and "cos_hour" not in df_input.columns:
            df_input["cos_hour"] = np.round(np.cos(2 * np.pi * ts.dt.hour / 24.0), 4)
        if "month" in feature_cols and "month" not in df_input.columns:
            df_input["month"] = ts.dt.month
        if "day_of_year" in feature_cols and "day_of_year" not in df_input.columns:
            try:
                df_input["day_of_year"] = ts.dt.day_of_year
            except AttributeError:
                df_input["day_of_year"] = ts.dt.dayofyear
        if "is_daylight" in feature_cols and "is_daylight" not in df_input.columns:
            df_input["is_daylight"] = ((ts.dt.hour >= 6) & (ts.dt.hour <= 18)).astype(float)

    # Domain feature derivations
    if "ghi_w_m2" in df_input.columns and "generation_kw" in df_input.columns:
        exp_power = (df_input["ghi_w_m2"] / 1000.0) * 5.0
        if "power_irradiance_diff" in feature_cols and "power_irradiance_diff" not in df_input.columns:
            df_input["power_irradiance_diff"] = np.round(df_input["generation_kw"] - exp_power, 4)
        if "performance_ratio" in feature_cols and "performance_ratio" not in df_input.columns:
            df_input["performance_ratio"] = np.round(df_input["generation_kw"] / (exp_power + 0.05), 4)

    if "module_temp_c" in feature_cols and ("module_temp_c" not in df_input.columns or df_input["module_temp_c"].isna().any()):
        if "ambient_temp_c" in df_input.columns and "ghi_w_m2" in df_input.columns:
            df_input["module_temp_c"] = df_input["ambient_temp_c"] + (df_input["ghi_w_m2"] / 800.0) * 25.0
        else:
            df_input["module_temp_c"] = 28.0

    if "relative_humidity_pct" in feature_cols and "relative_humidity_pct" not in df_input.columns:
        df_input["relative_humidity_pct"] = 50.0

    if "cloud_cover_pct" in feature_cols and "cloud_cover_pct" not in df_input.columns:
        df_input["cloud_cover_pct"] = 15.0

    # Impute remaining missing features with 0.0
    for col in feature_cols:
        if col not in df_input.columns:
            df_input[col] = 0.0

    X_scaled = scaler.transform(df_input[feature_cols].values)
    raw_scores = model.decision_function(X_scaled)
    labels = model.predict(X_scaled)

    # Normalized score: 0 (normal) to 1 (highly anomalous)
    norm_scores = np.clip(0.5 - (raw_scores / 0.3), 0.0, 1.0)

    results = []
    for label, score in zip(labels, norm_scores):
        is_anom = bool(label == -1)
        score_val = round(float(score), 4)

        if not is_anom:
            severity = "normal"
            explanation = "Observations follow expected historical solar & meteorological patterns."
        elif score_val > 0.85:
            severity = "high"
            explanation = "Substantial physical divergence (e.g. sharp generation drop despite strong sunlight or night generation)."
        elif score_val > 0.65:
            severity = "medium"
            explanation = "Moderate deviation from typical power-irradiance relationship."
        else:
            severity = "low"
            explanation = "Mild statistical outlier near the decision boundary."

        results.append({
            "is_anomaly": is_anom,
            "anomaly_score": score_val,
            "severity": severity,
            "explanation": explanation,
            "interpretation_caveat": (
                "Statistical anomaly detected; denotes unusual operational pattern, "
                "not a confirmed equipment or inverter hardware failure."
            ),
        })

    return results
