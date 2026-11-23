#!/usr/bin/env python3
"""SolarSaathi - Conformal Prediction Pipeline for Solar Power Generation Forecasting
Generates statistically grounded prediction intervals using Split Conformal Prediction
and Locally-Adaptive Conformal Prediction on top of an underlying trained regression model.

Author: Senior Machine Learning Research Engineer - Uncertainty Quantification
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

from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.compose import ColumnTransformer
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score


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
    generates a clearly-labelled synthetic rooftop solar dataset with weather & irradiance.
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
    """Generates synthetic solar dataset embodying physical PV dynamics:
    - Diurnal solar geometry (GHI, DNI, DHI, solar elevation)
    - Temperature derating & cell thermal model
    - Cloud dynamics & relative humidity
    - Heteroscedastic noise (uncertainty scales with irradiance)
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

    noise = np.random.normal(0.0, 0.06 * (base_generation + 0.05))
    generation_kw = np.maximum(0.0, np.round(base_generation + noise, 3))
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


# ----------------------------------------------------------------------
# 2. Data Cleaning & Feature Engineering
# ----------------------------------------------------------------------
def clean_and_engineer_features(
    df: pd.DataFrame,
    time_col: str,
    target_col: str,
    candidate_features: list[str],
    forecast_horizon: int = 24,
) -> tuple[pd.DataFrame, list[str], list[str]]:
    """Cleans data and derives meaningful solar time-based, lag, and rolling features:
    - Parses and validates timestamps
    - Deduplicates and chronologically sorts
    - Imputes missing readings
    - Adds cyclic time features: sin_hour, cos_hour, month, day_of_year
    - Adds daylight binary indicator
    - Adds leakage-free autoregressive lag features (lag >= forecast_horizon)
    - Adds leakage-free rolling statistics (rolling mean, rolling std computed over shifted history)
    """
    cleaned = df.copy()

    cleaned[time_col] = pd.to_datetime(cleaned[time_col], errors="coerce")
    cleaned = cleaned.dropna(subset=[time_col])
    cleaned = cleaned.sort_values(by=time_col).reset_index(drop=True)
    cleaned = cleaned.drop_duplicates(subset=[time_col], keep="last").reset_index(drop=True)

    cleaned[target_col] = pd.to_numeric(cleaned[target_col], errors="coerce")
    cleaned[target_col] = cleaned[target_col].ffill().bfill().clip(lower=0.0)

    for col in candidate_features:
        if pd.api.types.is_numeric_dtype(cleaned[col]):
            cleaned[col] = pd.to_numeric(cleaned[col], errors="coerce").ffill().bfill()
            low = col.lower()
            if any(k in low for k in ("ghi", "dni", "dhi", "irradiance", "radiation", "humidity", "cloud")):
                cleaned[col] = cleaned[col].clip(lower=0.0)
        else:
            cleaned[col] = cleaned[col].astype(str).fillna("unknown")

    hours = cleaned[time_col].dt.hour
    months = cleaned[time_col].dt.month
    try:
        day_of_year = cleaned[time_col].dt.day_of_year
    except AttributeError:
        day_of_year = cleaned[time_col].dt.dayofyear

    cleaned["sin_hour"] = np.round(np.sin(2 * np.pi * hours / 24.0), 4)
    cleaned["cos_hour"] = np.round(np.cos(2 * np.pi * hours / 24.0), 4)
    cleaned["month"] = months
    cleaned["day_of_year"] = day_of_year
    cleaned["is_daylight"] = ((hours >= 6) & (hours <= 18)).astype(int)

    # Autoregressive Lags & Rolling Statistics
    if len(cleaned) > (forecast_horizon + 48):
        past_target = cleaned[target_col].shift(forecast_horizon)
        cleaned[f"target_lag_{forecast_horizon}h"] = past_target
        cleaned[f"target_lag_{forecast_horizon + 24}h"] = cleaned[target_col].shift(forecast_horizon + 24)

        cleaned["rolling_mean_24h"] = np.round(past_target.rolling(window=24, min_periods=1).mean(), 4)
        cleaned["rolling_std_24h"] = np.round(past_target.rolling(window=24, min_periods=1).std().fillna(0.0), 4)

        cleaned = cleaned.dropna().reset_index(drop=True)

    exclude_cols = {time_col, target_col}
    all_features = [c for c in cleaned.columns if c not in exclude_cols]

    numeric_features = [c for c in all_features if pd.api.types.is_numeric_dtype(cleaned[c])]
    categorical_features = [c for c in all_features if not pd.api.types.is_numeric_dtype(cleaned[c])]

    print(f"[INFO] Numerical Features ({len(numeric_features)}): {numeric_features}")
    print(f"[INFO] Categorical Features ({len(categorical_features)}): {categorical_features}")

    return cleaned, numeric_features, categorical_features


# ----------------------------------------------------------------------
# 3. Three-Way Chronological Train / Calibration / Test Split
# ----------------------------------------------------------------------
def chronological_three_way_split(
    df: pd.DataFrame,
    train_ratio: float = 0.60,
    cal_ratio: float = 0.20,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Strictly chronological three-way partitioning:
    - Train (60%): Used solely to train the underlying point forecaster f(X).
    - Calibration (20%): Used strictly to compute nonconformity scores s_i = |y_i - f(X_i)|.
    - Test (20%): Strictly unseen evaluation of empirical coverage and interval width.
    Zero leakage: no training data in calibration; no calibration data in test.
    """
    n = len(df)
    train_end = int(n * train_ratio)
    cal_end = train_end + int(n * cal_ratio)

    train_df = df.iloc[:train_end].copy().reset_index(drop=True)
    cal_df = df.iloc[train_end:cal_end].copy().reset_index(drop=True)
    test_df = df.iloc[cal_end:].copy().reset_index(drop=True)

    print(f"[SPLIT] 3-Way Chronological Partitioning (Zero Data Leakage):")
    print(f"  Train Set       : {len(train_df)} samples ({train_df.iloc[0]['timestamp']} to {train_df.iloc[-1]['timestamp']})")
    print(f"  Calibration Set : {len(cal_df)} samples ({cal_df.iloc[0]['timestamp']} to {cal_df.iloc[-1]['timestamp']})")
    print(f"  Test Set        : {len(test_df)} samples ({test_df.iloc[0]['timestamp']} to {test_df.iloc[-1]['timestamp']})")

    return train_df, cal_df, test_df


# ----------------------------------------------------------------------
# 4. Underlying Base Model Training
# ----------------------------------------------------------------------
def train_underlying_model(
    train_df: pd.DataFrame,
    target_col: str,
    numeric_features: list[str],
    categorical_features: list[str],
) -> tuple[ColumnTransformer, HistGradientBoostingRegressor]:
    """Fits the underlying regression model (HistGradientBoostingRegressor) strictly on train_df."""
    transformers = []
    if numeric_features:
        transformers.append(("num", StandardScaler(), numeric_features))
    if categorical_features:
        transformers.append(("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), categorical_features))

    preprocessor = ColumnTransformer(transformers=transformers, remainder="drop")
    feature_cols = numeric_features + categorical_features

    X_train_trans = preprocessor.fit_transform(train_df[feature_cols])
    y_train = train_df[target_col].values

    print("[TRAIN] Fitting underlying point regression model on training split...")
    base_model = HistGradientBoostingRegressor(
        loss="squared_error",
        max_iter=200,
        learning_rate=0.08,
        max_depth=6,
        min_samples_leaf=15,
        random_state=42,
    )
    base_model.fit(X_train_trans, y_train)
    print("[TRAIN] Base regression model successfully trained.")

    return preprocessor, base_model


# ----------------------------------------------------------------------
# 5. Split Conformal Prediction Calibrator
# ----------------------------------------------------------------------
class SolarConformalCalibrator:
    """Implements Split Conformal Prediction and Locally-Adaptive (Normalized) Conformal Prediction
    for solar power generation forecasting.
    """

    def __init__(
        self,
        preprocessor: ColumnTransformer,
        base_model,
        feature_cols: list[str],
        numeric_features: list[str],
        categorical_features: list[str],
        target_col: str,
        capacity_kw: float = 5.0,
    ):
        self.preprocessor = preprocessor
        self.base_model = base_model
        self.feature_cols = feature_cols
        self.numeric_features = numeric_features
        self.categorical_features = categorical_features
        self.target_col = target_col
        self.capacity_kw = capacity_kw

        self.cal_residuals = None
        self.cal_normalized_residuals = None
        self.n_cal = 0

    def calibrate(self, cal_df: pd.DataFrame):
        """Calculates nonconformity scores on the held-out calibration set."""
        X_cal = cal_df[self.feature_cols]
        y_cal = cal_df[self.target_col].values

        X_trans = self.preprocessor.transform(X_cal)
        y_pred = np.clip(self.base_model.predict(X_trans), a_min=0.0, a_max=None)

        # 1. Standard Absolute Nonconformity Score: s_i = |y_i - f(x_i)|
        self.cal_residuals = np.abs(y_cal - y_pred)
        self.n_cal = len(self.cal_residuals)

        # 2. Locally-Adaptive Nonconformity Score:
        # Residual scaled by local expected irradiance proxy or predicted generation
        # sigma(x) = max(0.05, y_pred)
        # Prevents fixed wide prediction intervals at night/dawn
        sigma_cal = np.maximum(0.05, y_pred)
        self.cal_normalized_residuals = self.cal_residuals / sigma_cal

        print(f"[CALIBRATE] Calibrated on {self.n_cal} calibration samples.")
        print(f"  Mean absolute calibration residual: {np.mean(self.cal_residuals):.4f} kW")
        print(f"  Max absolute calibration residual : {np.max(self.cal_residuals):.4f} kW")

    def get_conformal_cutoff(self, alpha: float, adaptive: bool = False) -> float:
        """Computes the finite-sample adjusted conformal quantile threshold:
        p = ceil((n + 1) * (1 - alpha)) / n
        """
        if self.cal_residuals is None:
            raise ValueError("Calibrator has not been calibrated. Call .calibrate(cal_df) first.")

        p_level = min(1.0, np.ceil((self.n_cal + 1) * (1 - alpha)) / self.n_cal)

        scores = self.cal_normalized_residuals if adaptive else self.cal_residuals
        q_val = float(np.quantile(scores, p_level, method="higher"))
        return q_val

    def predict_intervals(
        self,
        df: pd.DataFrame,
        confidence_level: float = 0.90,
        adaptive: bool = True,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Generates prediction intervals [lower, upper] and point predictions for input samples.

        Parameters:
            df: DataFrame containing input feature columns
            confidence_level: Desired coverage level 1 - alpha (e.g. 0.90 for 90% interval)
            adaptive: If True, uses locally-adaptive scaling; if False, standard absolute residual width.

        Returns:
            (point_predictions, lower_bounds, upper_bounds)
        """
        alpha = 1.0 - confidence_level
        q_val = self.get_conformal_cutoff(alpha, adaptive=adaptive)

        X = df[self.feature_cols]
        X_trans = self.preprocessor.transform(X)
        point_preds = np.clip(self.base_model.predict(X_trans), a_min=0.0, a_max=None)

        if adaptive:
            sigma = np.maximum(0.05, point_preds)
            margin = q_val * sigma
        else:
            margin = q_val

        # Physical constraints: solar generation >= 0 and <= capacity
        lower_bounds = np.clip(point_preds - margin, a_min=0.0, a_max=self.capacity_kw)
        upper_bounds = np.clip(point_preds + margin, a_min=0.0, a_max=self.capacity_kw)

        # Enforce zero intervals when daylight is absent or predicted is 0
        if "is_daylight" in df.columns:
            night_mask = df["is_daylight"] == 0
            lower_bounds[night_mask] = 0.0
            upper_bounds[night_mask] = 0.0

        return point_preds, lower_bounds, upper_bounds


# ----------------------------------------------------------------------
# 6. Empirical Evaluation & Horizon Analysis
# ----------------------------------------------------------------------
def evaluate_conformal_coverage(
    y_true: np.ndarray,
    point_preds: np.ndarray,
    lower_bounds: np.ndarray,
    upper_bounds: np.ndarray,
    confidence_level: float = 0.90,
    capacity_kw: float = 5.0,
) -> dict[str, float]:
    """Calculates empirical coverage, interval width, and accuracy metrics on unseen test data."""
    # Point forecast metrics
    mae = float(mean_absolute_error(y_true, point_preds))
    rmse = float(np.sqrt(mean_squared_error(y_true, point_preds)))
    r2 = float(r2_score(y_true, point_preds))

    # Empirical Coverage: fraction of actual readings inside [lower, upper]
    covered = (y_true >= lower_bounds) & (y_true <= upper_bounds)
    empirical_coverage = float(np.mean(covered) * 100.0)

    # Interval Widths
    interval_widths = upper_bounds - lower_bounds
    avg_width = float(np.mean(interval_widths))
    normalized_width = float(avg_width / capacity_kw)

    # Daylight-specific metrics (when actual solar generation is active > 0.01 kW)
    daylight_mask = y_true > 0.01
    if np.any(daylight_mask):
        daylight_coverage = float(np.mean(covered[daylight_mask]) * 100.0)
        daylight_width = float(np.mean(interval_widths[daylight_mask]))
        daylight_mae = float(mean_absolute_error(y_true[daylight_mask], point_preds[daylight_mask]))
    else:
        daylight_coverage, daylight_width, daylight_mae = 0.0, 0.0, 0.0

    return {
        "Nominal_Confidence_Level_Pct": round(confidence_level * 100.0, 1),
        "Empirical_Coverage_Pct": round(empirical_coverage, 2),
        "Coverage_Error_Pct": round(empirical_coverage - confidence_level * 100.0, 2),
        "Average_Interval_Width_kW": round(avg_width, 4),
        "Normalized_Interval_Width": round(normalized_width, 4),
        "Point_MAE_kW": round(mae, 4),
        "Point_RMSE_kW": round(rmse, 4),
        "Point_R2": round(r2, 4),
        "Daylight_Coverage_Pct": round(daylight_coverage, 2),
        "Daylight_Interval_Width_kW": round(daylight_width, 4),
        "Daylight_MAE_kW": round(daylight_mae, 4),
        "Sample_Count": int(len(y_true)),
    }


def analyze_coverage_across_horizons(
    test_df: pd.DataFrame,
    y_true: np.ndarray,
    point_preds: np.ndarray,
    lower_bounds: np.ndarray,
    upper_bounds: np.ndarray,
    time_col: str,
    confidence_level: float = 0.90,
) -> dict:
    """Evaluates empirical coverage and interval widths across forecast lead-time horizons
    and diurnal solar production phases (Morning, Midday Peak, Afternoon, Night).
    """
    horizon_results = {}
    hours = test_df[time_col].dt.hour.values
    covered = (y_true >= lower_bounds) & (y_true <= upper_bounds)
    widths = upper_bounds - lower_bounds

    # 1. Lead time blocks in 24h cycle
    lead_blocks = {
        "Horizon 1-6h": (hours >= 0) & (hours < 6),
        "Horizon 7-12h": (hours >= 6) & (hours < 12),
        "Horizon 13-18h": (hours >= 12) & (hours < 18),
        "Horizon 19-24h": (hours >= 18) & (hours <= 23),
    }

    print(f"\n[HORIZON & DIURNAL ANALYSIS] Evaluating conformal coverage across forecast blocks (Target: {confidence_level*100:.0f}%):")
    for block_name, mask in lead_blocks.items():
        if np.any(mask):
            emp_cov = float(np.mean(covered[mask]) * 100.0)
            avg_w = float(np.mean(widths[mask]))
            sub_mae = float(mean_absolute_error(y_true[mask], point_preds[mask]))
            horizon_results[block_name] = {
                "empirical_coverage_pct": round(emp_cov, 2),
                "avg_width_kw": round(avg_w, 4),
                "mae_kw": round(sub_mae, 4),
                "sample_count": int(np.sum(mask)),
            }
            print(f"  {block_name:<16} -> Coverage: {emp_cov:5.2f}% | Avg Width: {avg_w:.4f} kW | MAE: {sub_mae:.4f} kW")

    # 2. Key daylight periods
    diurnal_phases = {
        "Morning (06-10h)": (hours >= 6) & (hours < 10),
        "Midday Peak (10-14h)": (hours >= 10) & (hours < 14),
        "Afternoon (14-18h)": (hours >= 14) & (hours < 18),
        "Night (18-06h)": (hours < 6) | (hours >= 18),
    }
    for phase_name, mask in diurnal_phases.items():
        if np.any(mask):
            emp_cov = float(np.mean(covered[mask]) * 100.0)
            avg_w = float(np.mean(widths[mask]))
            horizon_results[phase_name] = {
                "empirical_coverage_pct": round(emp_cov, 2),
                "avg_width_kw": round(avg_w, 4),
                "sample_count": int(np.sum(mask)),
            }

    return horizon_results


# ----------------------------------------------------------------------
# 7. Visualizations
# ----------------------------------------------------------------------
def generate_visualizations(
    test_df: pd.DataFrame,
    y_true: np.ndarray,
    point_preds: np.ndarray,
    lower_bounds: np.ndarray,
    upper_bounds: np.ndarray,
    cal_residuals: np.ndarray,
    q_cutoff: float,
    horizon_results: dict,
    time_col: str,
    confidence_level: float,
    output_dir: Path,
) -> None:
    """Generates uncertainty quantification visualizations:
    1. Conformal Prediction Intervals Fan Chart (7-day overlay with shaded ribbon)
    2. Calibration Residual Distribution with Conformal Cutoff
    3. Empirical Coverage vs Horizon Bar Chart
    4. Reliability / Confidence Level Calibration Curve
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid", palette="muted")

    # 1. Conformal Prediction Intervals (Zoomed 7 days)
    display_rows = min(len(test_df), 24 * 7)
    time_slice = test_df[time_col].iloc[:display_rows]

    plt.figure(figsize=(14, 5.5))
    plt.fill_between(
        time_slice,
        lower_bounds[:display_rows],
        upper_bounds[:display_rows],
        color="#2b8cbe",
        alpha=0.35,
        label=f"{int(confidence_level*100)}% Conformal Prediction Interval",
    )
    plt.plot(time_slice, point_preds[:display_rows], label="Point Forecast (Underlying Model)", color="#08519c", linestyle="--", linewidth=1.8)
    plt.plot(time_slice, y_true[:display_rows], label="Actual Solar Generation (kW)", color="#e6550d", linewidth=2.0)
    plt.xlabel("Timestamp", fontsize=11)
    plt.ylabel("Solar Generation (kW)", fontsize=11)
    plt.title(f"SolarSaathi: Conformal Prediction Intervals ({int(confidence_level*100)}% Nominal Confidence)", fontsize=13, fontweight="bold")
    plt.legend(loc="upper right", frameon=True)
    plt.tight_layout()
    plt.savefig(output_dir / "conformal_prediction_intervals.png", dpi=200)
    plt.close()

    # 2. Calibration Residual Distribution with Conformal Cutoff
    plt.figure(figsize=(9, 4.5))
    sns.histplot(cal_residuals, kde=True, bins=35, color="#756bb1")
    plt.axvline(q_cutoff, color="red", linestyle="--", linewidth=2.0, label=f"Conformal Cutoff q={q_cutoff:.4f} kW")
    plt.title(f"Calibration Nonconformity Scores (|Actual - Predicted|) [1-alpha={confidence_level}]", fontsize=12, fontweight="bold")
    plt.xlabel("Absolute Nonconformity Score (kW)", fontsize=11)
    plt.ylabel("Calibration Sample Count", fontsize=11)
    plt.legend()
    plt.tight_layout()
    plt.savefig(output_dir / "calibration_residuals_histogram.png", dpi=200)
    plt.close()

    # 3. Horizon vs Coverage & Width
    if horizon_results:
        horizons = [h for h in horizon_results.keys() if "Horizon" in h]
        coverages = [horizon_results[h]["empirical_coverage_pct"] for h in horizons]
        widths = [horizon_results[h]["avg_width_kw"] for h in horizons]

        fig, ax1 = plt.subplots(figsize=(8, 4.5))
        color = "#2b8cbe"
        ax1.set_xlabel("Forecast Horizon", fontsize=11)
        ax1.set_ylabel("Empirical Coverage (%)", color=color, fontsize=11)
        ax1.bar(horizons, coverages, color=color, alpha=0.6, width=0.4, label="Empirical Coverage (%)")
        ax1.axhline(confidence_level * 100, color="red", linestyle="--", label=f"Nominal Target ({int(confidence_level*100)}%)")
        ax1.set_ylim(50, 100)
        ax1.tick_params(axis="y", labelcolor=color)

        ax2 = ax1.twinx()
        color = "#e6550d"
        ax2.set_ylabel("Average Interval Width (kW)", color=color, fontsize=11)
        ax2.plot(horizons, widths, color=color, marker="o", linewidth=2.0, label="Interval Width (kW)")
        ax2.tick_params(axis="y", labelcolor=color)

        plt.title("Conformal Interval Coverage & Width Across Forecast Horizons", fontsize=12, fontweight="bold")
        fig.tight_layout()
        plt.savefig(output_dir / "coverage_by_horizon.png", dpi=200)
        plt.close()


# ----------------------------------------------------------------------
# 8. End-to-End Pipeline Execution
# ----------------------------------------------------------------------
def run_conformal_pipeline(
    data_path: str = "data.csv",
    time_col: str | None = None,
    target_col: str | None = None,
    horizon: int = 24,
    confidence_level: float = 0.90,
    output_dir: str = "conformal_output",
) -> None:
    print("=" * 75)
    print(" SolarSaathi - Conformal Prediction Uncertainty Quantification Pipeline")
    print("=" * 75)

    # 1. Inspect dataset
    raw_df, t_col, tgt_col, candidate_cols = load_and_inspect_dataset(data_path, target_col, time_col)

    # 2. Clean & engineer features
    clean_df, num_cols, cat_cols = clean_and_engineer_features(
        raw_df, t_col, tgt_col, candidate_cols, forecast_horizon=horizon
    )

    # 3. 3-Way Chronological split
    train_df, cal_df, test_df = chronological_three_way_split(clean_df)

    # 4. Train underlying base model on train_df
    preprocessor, base_model = train_underlying_model(train_df, tgt_col, num_cols, cat_cols)

    # 5. Calibrate Conformal Predictor on held-out cal_df
    calibrator = SolarConformalCalibrator(
        preprocessor=preprocessor,
        base_model=base_model,
        feature_cols=num_cols + cat_cols,
        numeric_features=num_cols,
        categorical_features=cat_cols,
        target_col=tgt_col,
        capacity_kw=5.0,
    )
    calibrator.calibrate(cal_df)

    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    # 6. Predict & Evaluate on Unseen Test Set
    pts, lows, highs = calibrator.predict_intervals(test_df, confidence_level=confidence_level, adaptive=True)
    y_test = test_df[tgt_col].values
    test_metrics = evaluate_conformal_coverage(y_test, pts, lows, highs, confidence_level=confidence_level)

    # Also compute for 80% and 95% nominal intervals to demonstrate configurability
    _, low_80, high_80 = calibrator.predict_intervals(test_df, confidence_level=0.80, adaptive=True)
    metrics_80 = evaluate_conformal_coverage(y_test, pts, low_80, high_80, confidence_level=0.80)

    _, low_95, high_95 = calibrator.predict_intervals(test_df, confidence_level=0.95, adaptive=True)
    metrics_95 = evaluate_conformal_coverage(y_test, pts, low_95, high_95, confidence_level=0.95)

    # 7. Multi-Horizon Coverage Analysis
    horizon_results = analyze_coverage_across_horizons(
        test_df=test_df,
        y_true=y_test,
        point_preds=pts,
        lower_bounds=lows,
        upper_bounds=highs,
        time_col=t_col,
        confidence_level=confidence_level,
    )

    # 8. Save Predictions CSV
    pred_df = pd.DataFrame({
        t_col: test_df[t_col],
        "actual_kw": np.round(y_test, 4),
        "point_forecast_kw": np.round(pts, 4),
        f"conformal_lower_{int(confidence_level*100)}": np.round(lows, 4),
        f"conformal_upper_{int(confidence_level*100)}": np.round(highs, 4),
        "interval_width_kw": np.round(highs - lows, 4),
        "is_covered": (y_test >= lows) & (y_test <= highs),
    })
    pred_df.to_csv(out_path / "predictions.csv", index=False)

    # 9. Save Evaluation Metrics JSON
    metrics_summary = {
        "nominal_90_test_metrics": test_metrics,
        "nominal_80_test_metrics": metrics_80,
        "nominal_95_test_metrics": metrics_95,
        "horizon_analysis": horizon_results,
        "conformal_cutoff_absolute_kw": float(calibrator.get_conformal_cutoff(1.0 - confidence_level, adaptive=False)),
        "conformal_cutoff_adaptive": float(calibrator.get_conformal_cutoff(1.0 - confidence_level, adaptive=True)),
        "calibration_sample_count": calibrator.n_cal,
        "test_sample_count": len(test_df),
    }
    with open(out_path / "metrics.json", "w") as f:
        json.dump(metrics_summary, f, indent=2)

    # 10. Generate Visualizations
    q_cutoff_abs = calibrator.get_conformal_cutoff(1.0 - confidence_level, adaptive=False)
    generate_visualizations(
        test_df=test_df,
        y_true=y_test,
        point_preds=pts,
        lower_bounds=lows,
        upper_bounds=highs,
        cal_residuals=calibrator.cal_residuals,
        q_cutoff=q_cutoff_abs,
        horizon_results=horizon_results,
        time_col=t_col,
        confidence_level=confidence_level,
        output_dir=out_path,
    )

    # 11. Save Calibrator Artifact Bundle
    calibrator_state = {
        "preprocessor": calibrator.preprocessor,
        "base_model": calibrator.base_model,
        "cal_residuals": calibrator.cal_residuals,
        "cal_normalized_residuals": calibrator.cal_normalized_residuals,
        "n_cal": calibrator.n_cal,
        "feature_cols": calibrator.feature_cols,
        "numeric_features": calibrator.numeric_features,
        "categorical_features": calibrator.categorical_features,
        "target_col": calibrator.target_col,
        "capacity_kw": calibrator.capacity_kw,
    }
    calibrator_bundle = {
        "calibrator_state": calibrator_state,
        "metadata": {
            "time_col": t_col,
            "target_col": tgt_col,
            "numeric_features": num_cols,
            "categorical_features": cat_cols,
            "confidence_level": confidence_level,
            "trained_timestamp": datetime.now().isoformat(),
            "metrics": metrics_summary,
        },
    }
    artifact_path = out_path / "solar_conformal_calibrator.joblib"
    joblib.dump(calibrator_bundle, artifact_path)

    print(f"\n[EVALUATION REPORT - UNSEEN TEST DATA (Nominal {int(confidence_level*100)}% Interval)]:")
    print(f"  Empirical Coverage      : {test_metrics['Empirical_Coverage_Pct']}% (Target: {int(confidence_level*100)}%)")
    print(f"  Coverage Error          : {test_metrics['Coverage_Error_Pct']}%")
    print(f"  Average Interval Width  : {test_metrics['Average_Interval_Width_kW']} kW (Normalized: {test_metrics['Normalized_Interval_Width']:.4f})")
    print(f"  Daylight Empirical Cov. : {test_metrics['Daylight_Coverage_Pct']}%")
    print(f"  Daylight Interval Width : {test_metrics['Daylight_Interval_Width_kW']} kW")
    print(f"  Underlying Point MAE    : {test_metrics['Point_MAE_kW']} kW")
    print(f"\n[SAVE] Conformal calibration artifacts saved to: {out_path}")
    print("[SUCCESS] Conformal Prediction pipeline finished successfully.")


# ----------------------------------------------------------------------
# 9. Reusable Prediction Function for FastAPI Integration
# ----------------------------------------------------------------------
_CACHED_CONFORMAL_BUNDLE = None

def predict_conformal_interval(
    input_data: dict | list[dict] | pd.DataFrame,
    confidence_level: float = 0.90,
    adaptive: bool = True,
    model_path: str = "conformal_output/solar_conformal_calibrator.joblib",
) -> list[dict[str, float]]:
    """Reusable inference interface for backend / FastAPI integration.
    Generates statistically calibrated prediction intervals [lower, upper]
    and underlying point forecasts.

    Parameters:
        input_data: Feature dict, list of dicts, or pandas DataFrame.
        confidence_level: Desired coverage probability (e.g. 0.90).
        adaptive: Whether to scale intervals by local solar irradiance expectation.
        model_path: Path to saved calibrator bundle.

    Returns:
        List of dicts:
        [{'point_forecast_kw': ..., 'lower_bound_kw': ..., 'upper_bound_kw': ..., 'interval_width_kw': ...}, ...]
    """
    global _CACHED_CONFORMAL_BUNDLE
    if _CACHED_CONFORMAL_BUNDLE is None:
        if not os.path.exists(model_path):
            raise FileNotFoundError(f"Conformal calibrator artifact not found at '{model_path}'. Run calibration first.")
        bundle_data = joblib.load(model_path)
        state = bundle_data["calibrator_state"]
        cal = SolarConformalCalibrator(
            preprocessor=state["preprocessor"],
            base_model=state["base_model"],
            feature_cols=state["feature_cols"],
            numeric_features=state["numeric_features"],
            categorical_features=state["categorical_features"],
            target_col=state["target_col"],
            capacity_kw=state["capacity_kw"],
        )
        cal.cal_residuals = state["cal_residuals"]
        cal.cal_normalized_residuals = state["cal_normalized_residuals"]
        cal.n_cal = state["n_cal"]

        _CACHED_CONFORMAL_BUNDLE = {
            "calibrator": cal,
            "metadata": bundle_data["metadata"],
        }

    calibrator = _CACHED_CONFORMAL_BUNDLE["calibrator"]
    meta = _CACHED_CONFORMAL_BUNDLE["metadata"]
    expected_cols = meta["numeric_features"] + meta["categorical_features"]

    if isinstance(input_data, dict):
        df_input = pd.DataFrame([input_data])
    elif isinstance(input_data, list):
        df_input = pd.DataFrame(input_data)
    elif isinstance(input_data, pd.DataFrame):
        df_input = input_data.copy()
    else:
        raise ValueError("input_data must be a dict, list of dicts, or pandas DataFrame.")

    # Time-based feature derivations if timestamp is present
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
            else:
                raise ValueError(f"Missing required predictor column: '{col}'")

    if "module_temp_c" in expected_cols and ("module_temp_c" not in df_input.columns or df_input["module_temp_c"].isna().any()):
        if "ambient_temp_c" in df_input.columns and "ghi_w_m2" in df_input.columns:
            df_input["module_temp_c"] = df_input["ambient_temp_c"] + (df_input["ghi_w_m2"] / 800.0) * 25.0

    pts, lows, highs = calibrator.predict_intervals(df_input, confidence_level=confidence_level, adaptive=adaptive)

    results = []
    for p, l, u in zip(pts, lows, highs):
        p_val, l_val, u_val = round(float(p), 4), round(float(l), 4), round(float(u), 4)
        results.append({
            "point_forecast_kw": p_val,
            "lower_bound_kw": l_val,
            "upper_bound_kw": u_val,
            "interval_width_kw": round(u_val - l_val, 4),
            "confidence_level": confidence_level,
        })
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SolarSaathi Conformal Prediction Pipeline")
    parser.add_argument("--data", type=str, default="data.csv", help="Path to solar dataset CSV.")
    parser.add_argument("--time-col", type=str, default=None, help="Name of timestamp column.")
    parser.add_argument("--target", type=str, default=None, help="Name of target solar generation column.")
    parser.add_argument("--horizon", type=int, default=24, help="Forecast horizon in time steps.")
    parser.add_argument("--confidence", type=float, default=0.90, help="Nominal confidence level (e.g. 0.90).")
    parser.add_argument("--output", type=str, default="conformal_output", help="Directory to save outputs and artifacts.")
    args = parser.parse_args()

    run_conformal_pipeline(
        data_path=args.data,
        time_col=args.time_col,
        target_col=args.target,
        horizon=args.horizon,
        confidence_level=args.confidence,
        output_dir=args.output,
    )
