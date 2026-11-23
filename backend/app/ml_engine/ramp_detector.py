"""HelioWise ML Engine - Supervised Down-Ramp Prediction Service"""

import logging
from typing import List, Dict, Any, Union
import numpy as np
import pandas as pd

from backend.app.ml_engine.model_loader import model_registry

logger = logging.getLogger("heliowise.ramp")


def run_ramp_prediction(
    input_data: Union[Dict[str, Any], List[Dict[str, Any]], pd.DataFrame],
) -> List[Dict[str, Any]]:
    """Predicts impending generation drops using the pre-loaded cost-sensitive XGBoost classifier."""
    if not model_registry.status["supervised_ramp_model"]["loaded"] or model_registry.ramp_bundle is None:
        raise RuntimeError("Ramp prediction model is not loaded or currently unavailable.")

    bundle = model_registry.ramp_bundle
    model = bundle["model"]
    scaler = bundle["scaler"]
    feature_names = bundle["feature_names"]
    threshold = bundle["optimal_threshold"]
    rated_capacity_kw = bundle["rated_capacity_kw"]
    horizon_hours = bundle["forecast_horizon_hours"]

    if isinstance(input_data, dict):
        df_in = pd.DataFrame([input_data])
    elif isinstance(input_data, list):
        df_in = pd.DataFrame(input_data)
    elif isinstance(input_data, pd.DataFrame):
        df_in = input_data.copy()
    else:
        raise ValueError("input_data must be a dict, list of dicts, or pandas DataFrame.")

    # Apply physical defaults and derivations for missing features
    if "timestamp" in df_in.columns:
        ts = pd.to_datetime(df_in["timestamp"], errors="coerce")
        hour = ts.dt.hour
        if "sin_hour" in feature_names and "sin_hour" not in df_in.columns:
            df_in["sin_hour"] = np.sin(2 * np.pi * hour / 24.0)
        if "cos_hour" in feature_names and "cos_hour" not in df_in.columns:
            df_in["cos_hour"] = np.cos(2 * np.pi * hour / 24.0)
        if "is_daylight" in feature_names and "is_daylight" not in df_in.columns:
            df_in["is_daylight"] = ((hour >= 6) & (hour <= 18)).astype(float)

    # Impute single-step lag features if single telemetry point is passed
    target_col = "generation_kw" if "generation_kw" in df_in.columns else "solar_generation"
    if target_col in df_in.columns:
        if "gen_lag1" in feature_names and "gen_lag1" not in df_in.columns:
            df_in["gen_lag1"] = df_in[target_col]
        if "gen_lag2" in feature_names and "gen_lag2" not in df_in.columns:
            df_in["gen_lag2"] = df_in[target_col]
        if "gen_diff1" in feature_names and "gen_diff1" not in df_in.columns:
            df_in["gen_diff1"] = 0.0
        if "gen_diff2" in feature_names and "gen_diff2" not in df_in.columns:
            df_in["gen_diff2"] = 0.0
        if "gen_rolling_mean_3h" in feature_names and "gen_rolling_mean_3h" not in df_in.columns:
            df_in["gen_rolling_mean_3h"] = df_in[target_col]
        if "gen_rolling_std_3h" in feature_names and "gen_rolling_std_3h" not in df_in.columns:
            df_in["gen_rolling_std_3h"] = 0.0

    if "ghi_w_m2" in df_in.columns:
        if "ghi_diff1" in feature_names and "ghi_diff1" not in df_in.columns:
            df_in["ghi_diff1"] = 0.0
        if "clear_sky_index" in feature_names and "clear_sky_index" not in df_in.columns:
            exp_p = (df_in["ghi_w_m2"] / 1000.0) * rated_capacity_kw
            df_in["clear_sky_index"] = np.clip(df_in[target_col] / np.maximum(exp_p, 0.1), 0.0, 2.0)
        if "diffuse_fraction" in feature_names and "diffuse_fraction" not in df_in.columns:
            dhi = df_in["dhi_w_m2"] if "dhi_w_m2" in df_in.columns else df_in["ghi_w_m2"] * 0.2
            df_in["diffuse_fraction"] = np.clip(dhi / np.maximum(df_in["ghi_w_m2"], 10.0), 0.0, 1.0)

    # Fill any remaining missing columns with 0.0
    for col in feature_names:
        if col not in df_in.columns:
            df_in[col] = 0.0

    X_scaled = scaler.transform(df_in[feature_names].values)
    probs = model.predict_proba(X_scaled)[:, 1]
    alerts = (probs >= threshold).astype(bool)

    results = []
    for prob, alert in zip(probs, alerts):
        prob_val = round(float(prob), 4)

        if alert:
            severity = "HIGH" if prob_val > 0.80 else "MODERATE"
            desc = (
                f"Down-ramp predicted within {horizon_hours} hour(s) (Probability: {prob_val*100:.1f}%). "
                f"Generation drop >= {bundle['ramp_threshold_ratio']*100:.0f}% of rated capacity expected."
            )
        else:
            severity = "NONE"
            desc = f"Stable generation pattern anticipated over the next {horizon_hours} hour(s)."

        results.append({
            "down_ramp_alert": bool(alert),
            "down_ramp_probability": prob_val,
            "decision_threshold": round(float(threshold), 4),
            "severity": severity,
            "forecast_horizon_hours": horizon_hours,
            "warning_lead_time": f"{horizon_hours} hour(s) ahead",
            "description": desc,
            "operational_caveat": (
                "Ramp alerts predict sudden meteorological/solar fuel fluctuations (e.g. cloud occlusion); "
                "they do not denote confirmed hardware failure or inverter tripping."
            ),
        })

    return results
