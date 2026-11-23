#!/usr/bin/env python3
"""SolarSaathi - Isolation Forest Anomaly Detection Module for Solar Generation
Identifies unusual operational patterns, sensor glitches, and irradiance-to-power
mismatches without making unsupported fault diagnoses.

Author: Senior Machine Learning Engineer - Renewable Energy Systems Anomaly Detection
"""

import os
import sys
import json
import argparse
from pathlib import Path
from datetime import datetime

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import joblib

from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler
from sklearn.compose import ColumnTransformer


# ----------------------------------------------------------------------
# 1. Dataset Loading & Inspection
# ----------------------------------------------------------------------
def load_and_inspect_dataset(
    path: str,
    target_col: str | None = None,
    time_col: str | None = None,
) -> tuple[pd.DataFrame, str, str, list[str]]:
    """Inspects the supplied dataset before selecting features.
    Does not assume fixed column names. If no dataset is provided or file does not exist,
    generates a clearly-labelled synthetic rooftop solar dataset with realistic operational variations.
    """
    if Path(path).exists():
        print(f"[INFO] Inspecting supplied dataset: '{path}'")
        df = pd.read_csv(path)
        print(f"[INFO] Dataset shape: {df.shape[0]} rows, {df.shape[1]} columns")
        print(f"[INFO] Available columns: {list(df.columns)}")
    else:
        print(f"[INFO] Supplied path '{path}' does not exist on disk.")
        print("[INFO] Generating clearly-labelled synthetic rooftop solar dataset for demonstration...")
        df = generate_synthetic_solar_data(days=90, freq="1h", rated_capacity_kw=5.0)

    # 1. Detect or validate timestamp column
    if time_col and time_col in df.columns:
        detected_time_col = time_col
    else:
        detected_time_col = None
        for col in df.columns:
            low = col.lower()
            if any(k in low for k in ("timestamp", "datetime", "date_time", "time", "date")):
                detected_time_col = col
                break
        if not detected_time_col:
            for col in df.columns:
                if pd.api.types.is_datetime64_any_dtype(df[col]) or pd.api.types.is_object_dtype(df[col]):
                    detected_time_col = col
                    break

    if not detected_time_col:
        raise ValueError("Could not identify a timestamp column. Please provide --time-col.")

    # 2. Detect or validate target column (generation)
    if target_col and target_col in df.columns:
        detected_target_col = target_col
    else:
        detected_target_col = None
        for col in df.columns:
            low = col.lower()
            if any(k in low for k in ("generation", "power", "kw", "output", "active_power", "target")):
                detected_target_col = col
                break
        if not detected_target_col:
            numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
            if numeric_cols:
                detected_target_col = numeric_cols[-1]

    if not detected_target_col:
        raise ValueError("Could not identify target solar generation column. Please provide --target.")

    # 3. Identify candidate predictor features
    candidate_features = [c for c in df.columns if c not in (detected_time_col, detected_target_col)]

    print(f"[INFO] Verified Timestamp Column : '{detected_time_col}'")
    print(f"[INFO] Verified Target Column    : '{detected_target_col}'")
    print(f"[INFO] Initial Available Predictors: {candidate_features}")

    return df, detected_time_col, detected_target_col, candidate_features


def generate_synthetic_solar_data(
    days: int = 90,
    freq: str = "1h",
    rated_capacity_kw: float = 5.0,
    random_seed: int = 42,
) -> pd.DataFrame:
    """Generates synthetic solar dataset with occasional operational anomalies:
    - Normal diurnal PV generation & clear-sky physics
    - Injected occasional deviations (e.g. daytime sudden power curtailment, inverter trip, sensor clipping)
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
    solar_elevation_proxy = np.zeros(len(timestamps))
    solar_elevation_proxy[daylight] = np.sin((hour[daylight] - 6) / 12.0 * np.pi)

    seasonal_factor = 0.85 + 0.15 * np.cos((day_of_year - 172) / 365.0 * 2 * np.pi)
    clear_sky_ghi = solar_elevation_proxy * 1000.0 * seasonal_factor

    cloud_noise = np.random.beta(a=2, b=5, size=len(timestamps))
    cloud_cover_pct = np.clip(cloud_noise * 100.0, 0.0, 100.0)
    cloud_transmittance = 1.0 - 0.75 * (cloud_cover_pct / 100.0) ** 1.5

    ghi = clear_sky_ghi * cloud_transmittance
    dni = np.maximum(0.0, (ghi - 150.0 * (1 - cloud_transmittance)) * (solar_elevation_proxy > 0.1))
    dhi = np.maximum(0.0, ghi - dni * solar_elevation_proxy)

    ambient_temp = 24.0 + 8.0 * np.sin((hour - 9) / 24.0 * 2 * np.pi) + np.random.normal(0, 1.2, size=len(timestamps))
    relative_humidity = np.clip(85.0 - (ambient_temp - 20.0) * 2.5 + np.random.normal(0, 3.0, size=len(timestamps)), 20.0, 98.0)
    module_temp = ambient_temp + (ghi / 800.0) * 25.0

    temp_derate = 1.0 - 0.004 * np.maximum(0.0, module_temp - 25.0)
    base_generation = (ghi / 1000.0) * rated_capacity_kw * temp_derate
    generation_kw = np.maximum(0.0, np.round(base_generation * np.random.normal(1.0, 0.03, size=len(timestamps)), 3))
    generation_kw[~daylight] = 0.0

    # Inject realistic operational anomalies (~2.5% of samples)
    # Scenario A: Daytime inverter trip or grid curtailment (High GHI, zero generation)
    anomaly_indices_daytime = [250, 251, 514, 515, 822, 1100, 1101, 1530]
    for idx in anomaly_indices_daytime:
        if idx < len(generation_kw) and ghi[idx] > 400:
            generation_kw[idx] = 0.02

    # Scenario B: Sensor stuck at high reading
    anomaly_indices_stuck = [700, 701, 1340]
    for idx in anomaly_indices_stuck:
        if idx < len(generation_kw):
            generation_kw[idx] = 4.85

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


# ----------------------------------------------------------------------
# 2. Data Cleaning & Feature Engineering
# ----------------------------------------------------------------------
def clean_and_engineer_features(
    df: pd.DataFrame,
    time_col: str,
    target_col: str,
    candidate_features: list[str],
    rated_capacity_kw: float = 5.0,
) -> tuple[pd.DataFrame, list[str]]:
    """Prepares solar telemetry and derives domain-specific physical anomaly indicators:
    - Parses timestamps, sorts chronologically, removes duplicates
    - Imputes missing readings
    - Expected power proxy from irradiance: P_exp = (GHI / 1000) * Capacity
    - Irradiance-to-power mismatch: P_actual - P_expected
    - Performance ratio: P_actual / (P_expected + 0.05)
    - Cyclic hour representations
    """
    cleaned = df.copy()

    cleaned[time_col] = pd.to_datetime(cleaned[time_col], errors="coerce")
    cleaned = cleaned.dropna(subset=[time_col])
    cleaned = cleaned.sort_values(by=time_col).reset_index(drop=True)
    cleaned = cleaned.drop_duplicates(subset=[time_col], keep="last").reset_index(drop=True)

    cleaned[target_col] = pd.to_numeric(cleaned[target_col], errors="coerce").ffill().bfill().clip(lower=0.0)

    for col in candidate_features:
        if pd.api.types.is_numeric_dtype(cleaned[col]):
            cleaned[col] = pd.to_numeric(cleaned[col], errors="coerce").ffill().bfill()
            low = col.lower()
            if any(k in low for k in ("ghi", "dni", "dhi", "irradiance", "radiation", "humidity", "cloud")):
                cleaned[col] = cleaned[col].clip(lower=0.0)

    hours = cleaned[time_col].dt.hour
    months = cleaned[time_col].dt.month

    cleaned["sin_hour"] = np.round(np.sin(2 * np.pi * hours / 24.0), 4)
    cleaned["cos_hour"] = np.round(np.cos(2 * np.pi * hours / 24.0), 4)
    cleaned["is_daylight"] = ((hours >= 6) & (hours <= 18)).astype(float)

    # Physical solar domain anomaly features
    ghi_col = None
    for col in cleaned.columns:
        if "ghi" in col.lower() or "irradiance" in col.lower():
            ghi_col = col
            break

    if ghi_col:
        # Expected power from irradiance
        expected_power = (cleaned[ghi_col] / 1000.0) * rated_capacity_kw
        cleaned["power_irradiance_diff"] = np.round(cleaned[target_col] - expected_power, 4)
        cleaned["performance_ratio"] = np.round(cleaned[target_col] / (expected_power + 0.05), 4)
    else:
        cleaned["power_irradiance_diff"] = 0.0
        cleaned["performance_ratio"] = 1.0

    exclude_cols = {time_col}
    feature_cols = [c for c in cleaned.columns if c not in exclude_cols]
    print(f"[INFO] Anomaly Feature Set ({len(feature_cols)}): {feature_cols}")

    return cleaned, feature_cols


# ----------------------------------------------------------------------
# 3. Isolation Forest Pipeline Construction & Fitting
# ----------------------------------------------------------------------
def train_isolation_forest(
    df: pd.DataFrame,
    feature_cols: list[str],
    contamination: float | str = 0.03,
    n_estimators: int = 150,
    random_state: int = 42,
) -> tuple[StandardScaler, IsolationForest, np.ndarray, np.ndarray]:
    """Trains an IsolationForest model on the engineered features:
    - contamination: Expected anomaly rate (tunable float e.g. 0.01 - 0.05, or 'auto')
    - Returns scaler, fitted model, anomaly_labels (-1 anomaly, +1 normal), and normalized anomaly scores [0, 1]
    """
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(df[feature_cols].values)

    print(f"\n[TRAIN] Fitting IsolationForest (n_estimators={n_estimators}, contamination={contamination})...")
    iso_forest = IsolationForest(
        n_estimators=n_estimators,
        contamination=contamination,
        max_samples="auto",
        random_state=random_state,
        n_jobs=-1,
    )
    iso_forest.fit(X_scaled)

    # decision_function: Average anomaly score of X of the base classifiers.
    # Negative values indicate anomalies; positive values indicate normal observations.
    raw_scores = iso_forest.decision_function(X_scaled)
    labels = iso_forest.predict(X_scaled)  # -1 = anomaly, 1 = normal

    # Normalized anomaly score: higher score = more anomalous (0 to 1)
    # s = 0.5 - raw_score
    normalized_scores = np.clip(0.5 - (raw_scores / (2 * np.std(raw_scores) + 1e-6)), 0.0, 1.0)

    print(f"[TRAIN] Anomaly detection complete. Total samples: {len(df)}")
    return scaler, iso_forest, labels, normalized_scores


# ----------------------------------------------------------------------
# 4. Unsupervised Anomaly Diagnostic Analysis
# ----------------------------------------------------------------------
def analyze_detected_anomalies(
    df: pd.DataFrame,
    labels: np.ndarray,
    scores: np.ndarray,
    time_col: str,
    target_col: str,
) -> dict:
    """Analyzes detected anomalous observations against temporal and solar generation patterns.
    Clearly notes that this evaluation is unsupervised since ground truth fault labels are absent.
    """
    is_anomaly = labels == -1
    n_anomalies = int(np.sum(is_anomaly))
    anomaly_rate = round(float(n_anomalies / len(df) * 100.0), 2)

    df_anom = df[is_anomaly].copy()
    hours = df[time_col].dt.hour

    # Breakdown by daylight regime
    daylight_mask = (hours >= 6) & (hours <= 18)
    daytime_anomalies = int(np.sum(is_anomaly & daylight_mask))
    nighttime_anomalies = int(np.sum(is_anomaly & (~daylight_mask)))

    # Identify high irradiance underperformance (severe generation deficit during sun hours)
    ghi_col = None
    for col in df.columns:
        if "ghi" in col.lower() or "irradiance" in col.lower():
            ghi_col = col
            break

    if ghi_col:
        high_sun_mask = (df[ghi_col] > 400.0) & daylight_mask
        underperformance_anomalies = int(np.sum(is_anomaly & high_sun_mask & (df[target_col] < 0.2)))
    else:
        underperformance_anomalies = 0

    analysis_results = {
        "evaluation_type": "Unsupervised (No ground truth failure labels supplied)",
        "total_observations": int(len(df)),
        "detected_anomalies_count": n_anomalies,
        "empirical_anomaly_rate_pct": anomaly_rate,
        "daytime_anomalies_count": daytime_anomalies,
        "nighttime_anomalies_count": nighttime_anomalies,
        "high_irradiance_underperformance_count": underperformance_anomalies,
        "mean_anomaly_score": round(float(np.mean(scores)), 4),
        "mean_anomaly_score_inliers": round(float(np.mean(scores[~is_anomaly])), 4),
        "mean_anomaly_score_outliers": round(float(np.mean(scores[is_anomaly])), 4),
        "disclaimer": (
            "An anomaly represents a statistical deviation from standard historical patterns. "
            "It does NOT automatically indicate hardware failure, inverter breakdown, or PV degradation. "
            "Unusual patterns may result from grid curtailment, temporary external shading, or weather extremes."
        ),
    }

    print("\n[ANOMALY DIAGNOSTIC SUMMARY]:")
    print(f"  Total Anomalies Detected : {n_anomalies} ({anomaly_rate}%)")
    print(f"  Daytime Anomalies        : {daytime_anomalies}")
    print(f"  Nighttime Anomalies      : {nighttime_anomalies}")
    print(f"  High-Sun Generation Drops: {underperformance_anomalies} (potential curtailment / trip)")
    print(f"  Outlier Mean Anomaly Score: {analysis_results['mean_anomaly_score_outliers']}")
    print(f"  Inlier Mean Anomaly Score : {analysis_results['mean_anomaly_score_inliers']}")

    return analysis_results


# ----------------------------------------------------------------------
# 5. Visualizations
# ----------------------------------------------------------------------
def generate_visualizations(
    df: pd.DataFrame,
    labels: np.ndarray,
    scores: np.ndarray,
    time_col: str,
    target_col: str,
    output_dir: Path,
) -> None:
    """Generates:
    1. Anomaly Timeline (Generation with highlighted red anomaly scatter points)
    2. GHI vs. Generation scatter (showing outliers below normal power curve)
    3. Anomaly Score Distribution Histogram
    4. Hourly Breakdown of Anomalies
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid", palette="muted")

    is_anomaly = labels == -1

    # 1. Timeline View (Zoomed 14 days for scannability)
    display_rows = min(len(df), 24 * 14)
    df_sub = df.iloc[:display_rows].copy()
    anom_sub = is_anomaly[:display_rows]

    plt.figure(figsize=(14, 5.5))
    plt.plot(df_sub[time_col], df_sub[target_col], label="Normal Solar Generation (kW)", color="#1f77b4", alpha=0.75, linewidth=1.8)
    if np.any(anom_sub):
        plt.scatter(
            df_sub[time_col].iloc[anom_sub],
            df_sub[target_col].iloc[anom_sub],
            color="#d62728",
            label="Detected Anomaly (Outlier)",
            s=45,
            edgecolors="black",
            zorder=5,
        )
    plt.xlabel("Timestamp", fontsize=11)
    plt.ylabel("Solar Generation (kW)", fontsize=11)
    plt.title("SolarSaathi: Anomaly Detection Timeline (14-Day Window)", fontsize=13, fontweight="bold")
    plt.legend(loc="upper right", frameon=True)
    plt.tight_layout()
    plt.savefig(output_dir / "anomaly_timeline.png", dpi=200)
    plt.close()

    # 2. GHI vs Generation Scatter with Anomalies
    ghi_col = None
    for col in df.columns:
        if "ghi" in col.lower() or "irradiance" in col.lower():
            ghi_col = col
            break

    if ghi_col:
        plt.figure(figsize=(9, 5))
        plt.scatter(df[ghi_col][~is_anomaly], df[target_col][~is_anomaly], alpha=0.3, color="#1f77b4", s=20, label="Normal Operation")
        plt.scatter(df[ghi_col][is_anomaly], df[target_col][is_anomaly], alpha=0.85, color="#d62728", s=40, edgecolors="black", label="Detected Anomaly")
        plt.xlabel("Global Horizontal Irradiance (GHI) [W/m^2]", fontsize=11)
        plt.ylabel("Solar Generation (kW)", fontsize=11)
        plt.title("Physical Power vs. Irradiance Distribution with Anomalies", fontsize=12, fontweight="bold")
        plt.legend(frameon=True)
        plt.tight_layout()
        plt.savefig(output_dir / "anomaly_ghi_scatter.png", dpi=200)
        plt.close()

    # 3. Anomaly Score Distribution
    plt.figure(figsize=(8, 4.5))
    sns.histplot(scores[~is_anomaly], kde=True, bins=35, color="#2ca02c", label="Normal Observations", stat="density")
    sns.histplot(scores[is_anomaly], kde=True, bins=25, color="#d62728", label="Anomalous Observations", stat="density")
    plt.axvline(np.min(scores[is_anomaly]) if np.any(is_anomaly) else 0.5, color="black", linestyle="--", linewidth=1.5, label="Decision Threshold")
    plt.title("Isolation Forest Anomaly Score Distribution", fontsize=12, fontweight="bold")
    plt.xlabel("Normalized Anomaly Score (Higher = More Anomalous)", fontsize=11)
    plt.ylabel("Density", fontsize=11)
    plt.legend()
    plt.tight_layout()
    plt.savefig(output_dir / "anomaly_score_distribution.png", dpi=200)
    plt.close()

    # 4. Hourly Distribution of Anomalies
    hours = df[time_col].dt.hour
    hourly_counts = pd.Series(0, index=range(24))
    if np.any(is_anomaly):
        counts = hours[is_anomaly].value_counts()
        hourly_counts.update(counts)

    plt.figure(figsize=(10, 4))
    hourly_counts.plot(kind="bar", color="#e377c2", edgecolor="black")
    plt.title("Hourly Distribution of Detected Anomalies", fontsize=12, fontweight="bold")
    plt.xlabel("Hour of Day (0 - 23)", fontsize=11)
    plt.ylabel("Anomaly Count", fontsize=11)
    plt.xticks(rotation=0)
    plt.tight_layout()
    plt.savefig(output_dir / "anomaly_hourly_breakdown.png", dpi=200)
    plt.close()


# ----------------------------------------------------------------------
# 6. End-to-End Pipeline Execution
# ----------------------------------------------------------------------
def run_anomaly_pipeline(
    data_path: str = "data.csv",
    time_col: str | None = None,
    target_col: str | None = None,
    contamination: float | str = 0.03,
    n_estimators: int = 150,
    output_dir: str = "anomaly_output",
) -> None:
    print("=" * 75)
    print(" SolarSaathi - Isolation Forest Solar Generation Anomaly Detection")
    print("=" * 75)

    # Parse contamination CLI parameter
    try:
        contam_val = float(contamination)
    except ValueError:
        contam_val = contamination

    # 1. Inspect dataset
    raw_df, t_col, tgt_col, candidate_cols = load_and_inspect_dataset(data_path, target_col, time_col)

    # 2. Clean & engineer domain anomaly features
    clean_df, feature_cols = clean_and_engineer_features(raw_df, t_col, tgt_col, candidate_cols)

    # 3. Train Isolation Forest
    scaler, model, labels, scores = train_isolation_forest(
        df=clean_df,
        feature_cols=feature_cols,
        contamination=contam_val,
        n_estimators=n_estimators,
    )

    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    # 4. Analyze Detected Anomalies
    analysis_results = analyze_detected_anomalies(
        df=clean_df,
        labels=labels,
        scores=scores,
        time_col=t_col,
        target_col=tgt_col,
    )

    # 5. Save Detected Anomalies CSV
    output_df = clean_df.copy()
    output_df["is_anomaly"] = labels == -1
    output_df["anomaly_score"] = np.round(scores, 4)
    output_df.to_csv(out_path / "anomalies_detected.csv", index=False)

    # 6. Save Metrics JSON
    with open(out_path / "metrics.json", "w") as f:
        json.dump(analysis_results, f, indent=2)

    # 7. Generate Visualizations
    generate_visualizations(
        df=clean_df,
        labels=labels,
        scores=scores,
        time_col=t_col,
        target_col=tgt_col,
        output_dir=out_path,
    )

    # 8. Save Pipeline Model Artifact Bundle
    bundle = {
        "scaler": scaler,
        "model": model,
        "feature_cols": feature_cols,
        "time_col": t_col,
        "target_col": tgt_col,
        "contamination": contamination,
        "trained_timestamp": datetime.now().isoformat(),
        "decision_threshold": float(np.min(scores[labels == -1])) if np.any(labels == -1) else 0.5,
    }
    joblib.dump(bundle, out_path / "solar_isolation_forest.joblib")
    print(f"\n[SAVE] Model artifact bundle saved to: {out_path / 'solar_isolation_forest.joblib'}")
    print("[SUCCESS] Anomaly detection pipeline execution finished.")


# ----------------------------------------------------------------------
# 7. Reusable Prediction Function for FastAPI Integration
# ----------------------------------------------------------------------
_CACHED_ANOMALY_BUNDLE = None

def detect_solar_anomaly(
    input_data: dict | list[dict] | pd.DataFrame,
    model_path: str = "anomaly_output/solar_isolation_forest.joblib",
) -> list[dict]:
    """Inference interface for FastAPI / Android integration.
    Scores telemetry records and categorizes anomaly severity.

    Parameters:
        input_data: Feature dict, list of dicts, or pandas DataFrame.
        model_path: Path to saved model bundle.

    Returns:
        List of dicts:
        [{
            'is_anomaly': bool,
            'anomaly_score': float,
            'severity': 'normal' | 'low' | 'medium' | 'high',
            'explanation': str,
            'interpretation_caveat': str
        }, ...]
    """
    global _CACHED_ANOMALY_BUNDLE
    if _CACHED_ANOMALY_BUNDLE is None:
        if not os.path.exists(model_path):
            raise FileNotFoundError(f"Model artifact not found at '{model_path}'. Run training first.")
        _CACHED_ANOMALY_BUNDLE = joblib.load(model_path)

    scaler = _CACHED_ANOMALY_BUNDLE["scaler"]
    model = _CACHED_ANOMALY_BUNDLE["model"]
    feature_cols = _CACHED_ANOMALY_BUNDLE["feature_cols"]
    threshold = _CACHED_ANOMALY_BUNDLE["decision_threshold"]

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
    for label, score, row in zip(labels, norm_scores, df_input.to_dict(orient="records")):
        is_anom = bool(label == -1)
        score_val = round(float(score), 4)

        # Determine severity level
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
            "interpretation_caveat": "Statistical anomaly detected; does not guarantee physical equipment failure.",
        })

    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SolarSaathi Isolation Forest Anomaly Detection")
    parser.add_argument("--data", type=str, default="data.csv", help="Path to solar dataset CSV.")
    parser.add_argument("--time-col", type=str, default=None, help="Name of timestamp column.")
    parser.add_argument("--target", type=str, default=None, help="Name of target solar generation column.")
    parser.add_argument("--contamination", type=str, default="0.03", help="Contamination rate (e.g. 0.03 or 'auto').")
    parser.add_argument("--n-estimators", type=int, default=150, help="Number of trees in Isolation Forest.")
    parser.add_argument("--output", type=str, default="anomaly_output", help="Directory to save outputs and artifacts.")
    args = parser.parse_args()

    run_anomaly_pipeline(
        data_path=args.data,
        time_col=args.time_col,
        target_col=args.target,
        contamination=args.contamination,
        n_estimators=args.n_estimators,
        output_dir=args.output,
    )
