#!/usr/bin/env python3
"""SolarSaathi - Uncertainty-Aware Solar Generation Quantile Regression Pipeline
Estimates lower (10th), median (50th), and upper (90th) percentiles of rooftop solar power generation
to communicate forecast uncertainty intervals.

Author: Senior Machine Learning Engineer - Uncertainty-Aware Renewable Energy Forecasting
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
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score, mean_pinball_loss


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
    - Cloud dynamics with heteroscedastic noise & relative humidity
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

    # Solar elevation proxy
    daylight = (hour >= 6) & (hour <= 18)
    solar_elevation_proxy = np.zeros(len(timestamps))
    solar_elevation_proxy[daylight] = np.sin((hour[daylight] - 6) / 12.0 * np.pi)

    seasonal_factor = 0.85 + 0.15 * np.cos((day_of_year - 172) / 365.0 * 2 * np.pi)
    clear_sky_ghi = solar_elevation_proxy * 1000.0 * seasonal_factor

    # Stochastic cloud dynamics producing realistic heteroscedastic generation variance
    cloud_noise = np.random.beta(a=2, b=5, size=len(timestamps))
    cloud_cover_pct = np.clip(cloud_noise * 100.0, 0.0, 100.0)
    cloud_transmittance = 1.0 - 0.75 * (cloud_cover_pct / 100.0) ** 1.5

    ghi = clear_sky_ghi * cloud_transmittance
    dni = np.maximum(0.0, (ghi - 150.0 * (1 - cloud_transmittance)) * (solar_elevation_proxy > 0.1))
    dhi = np.maximum(0.0, ghi - dni * solar_elevation_proxy)

    ambient_temp = 24.0 + 8.0 * np.sin((hour - 9) / 24.0 * 2 * np.pi) + np.random.normal(0, 1.2, size=len(timestamps))
    relative_humidity = np.clip(85.0 - (ambient_temp - 20.0) * 2.5 + np.random.normal(0, 3.0, size=len(timestamps)), 20.0, 98.0)
    module_temp = ambient_temp + (ghi / 800.0) * 25.0

    # Solar power generation with heteroscedastic noise (uncertainty increases with irradiance)
    temp_derate = 1.0 - 0.004 * np.maximum(0.0, module_temp - 25.0)
    base_generation = (ghi / 1000.0) * rated_capacity_kw * temp_derate

    # Heteroscedastic noise: uncertainty is proportional to daylight level
    noise = np.random.normal(0.0, 0.08 * (base_generation + 0.1))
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

    # Datetime handling
    cleaned[time_col] = pd.to_datetime(cleaned[time_col], errors="coerce")
    cleaned = cleaned.dropna(subset=[time_col])
    cleaned = cleaned.sort_values(by=time_col).reset_index(drop=True)
    cleaned = cleaned.drop_duplicates(subset=[time_col], keep="last").reset_index(drop=True)

    # Clean target
    cleaned[target_col] = pd.to_numeric(cleaned[target_col], errors="coerce")
    cleaned[target_col] = cleaned[target_col].ffill().bfill().clip(lower=0.0)

    # Clean initial candidate features
    for col in candidate_features:
        if pd.api.types.is_numeric_dtype(cleaned[col]):
            cleaned[col] = pd.to_numeric(cleaned[col], errors="coerce").ffill().bfill()
            low = col.lower()
            if any(k in low for k in ("ghi", "dni", "dhi", "irradiance", "radiation", "humidity", "cloud")):
                cleaned[col] = cleaned[col].clip(lower=0.0)
        else:
            cleaned[col] = cleaned[col].astype(str).fillna("unknown")

    # Time-based feature engineering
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

    # Leakage-Free Autoregressive Lags & Rolling Statistics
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
# 3. Chronological Train / Val / Test Split
# ----------------------------------------------------------------------
def chronological_split(
    df: pd.DataFrame,
    train_ratio: float = 0.70,
    val_ratio: float = 0.15,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Strictly chronological split without shuffling to guarantee zero data leakage."""
    n = len(df)
    train_end = int(n * train_ratio)
    val_end = train_end + int(n * val_ratio)

    train_df = df.iloc[:train_end].copy().reset_index(drop=True)
    val_df = df.iloc[train_end:val_end].copy().reset_index(drop=True)
    test_df = df.iloc[val_end:].copy().reset_index(drop=True)

    print(f"[SPLIT] Chronological Split: Train={len(train_df)}, Val={len(val_df)}, Test={len(test_df)}")
    return train_df, val_df, test_df


# ----------------------------------------------------------------------
# 4. Train Quantile Gradient Boosting Regressors
# ----------------------------------------------------------------------
def train_quantile_pipeline(
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    target_col: str,
    numeric_features: list[str],
    categorical_features: list[str],
    quantiles: list[float] = [0.10, 0.50, 0.90],
) -> dict:
    """Trains separate gradient boosting models for 10th, 50th (median), and 90th percentiles
    using scikit-learn's native HistGradientBoostingRegressor with quantile loss.
    """
    transformers = []
    if numeric_features:
        transformers.append(("num", StandardScaler(), numeric_features))
    if categorical_features:
        transformers.append(("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), categorical_features))

    preprocessor = ColumnTransformer(transformers=transformers, remainder="drop")

    feature_cols = numeric_features + categorical_features
    X_train_raw = train_df[feature_cols]
    y_train = train_df[target_col].values

    # Fit preprocessor strictly on train set
    X_train_trans = preprocessor.fit_transform(X_train_raw)

    models = {}
    print("\n[TRAIN] Training Quantile Regressors (10th, 50th, 90th percentiles)...")

    for q in quantiles:
        print(f"  Training model for quantile q={q:.2f}...")
        model = HistGradientBoostingRegressor(
            loss="quantile",
            quantile=q,
            max_iter=200,
            learning_rate=0.05,
            max_depth=5,
            min_samples_leaf=15,
            random_state=42,
        )
        model.fit(X_train_trans, y_train)
        models[f"q{int(q*100)}"] = model

    bundle = {
        "preprocessor": preprocessor,
        "models": models,
        "quantiles": quantiles,
        "feature_cols": feature_cols,
        "numeric_features": numeric_features,
        "categorical_features": categorical_features,
        "target_col": target_col,
    }
    return bundle


# ----------------------------------------------------------------------
# 5. Quantile Prediction, Crossing Check & Physical Post-Processing
# ----------------------------------------------------------------------
def predict_and_validate_quantiles(
    bundle: dict,
    df: pd.DataFrame,
    feature_cols: list[str],
) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict]:
    """Generates predictions for q10, q50, q90, checks for quantile crossing violations,
    and applies monotonic rearrangement post-processing.
    """
    preprocessor = bundle["preprocessor"]
    models = bundle["models"]

    X = df[feature_cols]
    X_trans = preprocessor.transform(X)

    raw_q10 = models["q10"].predict(X_trans)
    raw_q50 = models["q50"].predict(X_trans)
    raw_q90 = models["q90"].predict(X_trans)

    # Check for quantile crossing: violations where q10 > q50 or q50 > q90
    crossings = (raw_q10 > raw_q50) | (raw_q50 > raw_q90)
    crossing_count = int(np.sum(crossings))
    crossing_rate_pct = round(float(crossing_count / len(df) * 100.0), 2)

    # Monotonic rearrangement: ensure q10 <= q50 <= q90
    stacked = np.column_stack([raw_q10, raw_q50, raw_q90])
    sorted_quantiles = np.sort(stacked, axis=1)

    # Physical clipping: generation cannot be negative
    sorted_quantiles = np.clip(sorted_quantiles, a_min=0.0, a_max=None)

    q10 = sorted_quantiles[:, 0]
    q50 = sorted_quantiles[:, 1]
    q90 = sorted_quantiles[:, 2]

    diagnostics = {
        "crossing_violations_count": crossing_count,
        "crossing_violation_rate_pct": crossing_rate_pct,
        "total_samples": len(df),
    }

    return q10, q50, q90, diagnostics


# ----------------------------------------------------------------------
# 6. Uncertainty & Interval Evaluation
# ----------------------------------------------------------------------
def evaluate_quantiles(
    y_true: np.ndarray,
    q10: np.ndarray,
    q50: np.ndarray,
    q90: np.ndarray,
    diagnostics: dict,
    capacity_kw: float | None = None,
) -> dict[str, float]:
    """Evaluates median accuracy and interval calibration metrics:
    - Median Accuracy: MAE, RMSE, R²
    - PICP: Prediction Interval Coverage Probability (nominal target = 80%)
    - MPIW: Mean Prediction Interval Width in kW
    - NMPIW: Normalized Prediction Interval Width
    - Pinball Loss for q=0.10, 0.50, 0.90
    - Daylight-specific PICP & MPIW
    """
    # 1. Median Point Forecast Accuracy
    median_mae = float(mean_absolute_error(y_true, q50))
    median_rmse = float(np.sqrt(mean_squared_error(y_true, q50)))
    median_r2 = float(r2_score(y_true, q50))

    # 2. Prediction Interval Coverage Probability (PICP) for [q10, q90]
    # In an 80% interval, approximately 80% of true readings should fall inside
    covered = (y_true >= q10) & (y_true <= q90)
    picp = float(np.mean(covered) * 100.0)

    # 3. Mean Prediction Interval Width (MPIW)
    interval_widths = q90 - q10
    mpiw = float(np.mean(interval_widths))
    ref_capacity = capacity_kw if capacity_kw else (float(np.max(y_true)) if np.max(y_true) > 0 else 1.0)
    nmpiw = float(mpiw / ref_capacity)

    # 4. Quantile Pinball Loss
    pinball_q10 = float(mean_pinball_loss(y_true, q10, alpha=0.10))
    pinball_q50 = float(mean_pinball_loss(y_true, q50, alpha=0.50))
    pinball_q90 = float(mean_pinball_loss(y_true, q90, alpha=0.90))
    mean_pinball = float((pinball_q10 + pinball_q50 + pinball_q90) / 3.0)

    # 5. Daylight-specific Interval Metrics (P > 0.01 kW)
    daylight_mask = y_true > 0.01
    if np.any(daylight_mask):
        daylight_picp = float(np.mean(covered[daylight_mask]) * 100.0)
        daylight_mpiw = float(np.mean(interval_widths[daylight_mask]))
        daylight_mae = float(mean_absolute_error(y_true[daylight_mask], q50[daylight_mask]))
    else:
        daylight_picp, daylight_mpiw, daylight_mae = 0.0, 0.0, 0.0

    return {
        "Median_MAE_kW": round(median_mae, 4),
        "Median_RMSE_kW": round(median_rmse, 4),
        "Median_R2": round(median_r2, 4),
        "PICP_Coverage_Pct": round(picp, 2),
        "Nominal_Target_Coverage_Pct": 80.0,
        "MPIW_Interval_Width_kW": round(mpiw, 4),
        "NMPIW_Normalized_Width": round(nmpiw, 4),
        "Pinball_Loss_q10": round(pinball_q10, 4),
        "Pinball_Loss_q50": round(pinball_q50, 4),
        "Pinball_Loss_q90": round(pinball_q90, 4),
        "Mean_Pinball_Loss": round(mean_pinball, 4),
        "Daylight_PICP_Coverage_Pct": round(daylight_picp, 2),
        "Daylight_MPIW_Width_kW": round(daylight_mpiw, 4),
        "Daylight_Median_MAE_kW": round(daylight_mae, 4),
        "Crossing_Violations_Rate_Pct": diagnostics["crossing_violation_rate_pct"],
        "Sample_Count": int(len(y_true)),
    }


# ----------------------------------------------------------------------
# 7. Visualizations
# ----------------------------------------------------------------------
def generate_visualizations(
    df: pd.DataFrame,
    y_true: np.ndarray,
    q10: np.ndarray,
    q50: np.ndarray,
    q90: np.ndarray,
    time_col: str,
    output_dir: Path,
    split_name: str,
) -> None:
    """Generates uncertainty visualizations:
    1. Prediction Interval Fan Chart (Actual vs q10, q50, q90 with shaded ribbon)
    2. Prediction Interval Width vs Generation Level (Heteroscedasticity)
    3. Residual Error Distribution for Median Prediction
    4. Interval Calibration / Coverage Reliability Bar Chart
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid", palette="muted")

    # 1. Uncertainty Fan Chart (Zoomed 7 days)
    display_rows = min(len(df), 24 * 7)
    time_slice = df[time_col].iloc[:display_rows]

    plt.figure(figsize=(14, 5.5))
    plt.fill_between(
        time_slice,
        q10[:display_rows],
        q90[:display_rows],
        color="#fd8d3c",
        alpha=0.35,
        label="80% Prediction Interval [q10 - q90]",
    )
    plt.plot(time_slice, q50[:display_rows], label="Median Forecast (q50)", color="#d94701", linewidth=1.8, linestyle="--")
    plt.plot(time_slice, y_true[:display_rows], label="Actual Solar Generation (kW)", color="#08519c", linewidth=2.0)
    plt.xlabel("Timestamp", fontsize=11)
    plt.ylabel("Solar Generation (kW)", fontsize=11)
    plt.title(f"SolarSaathi: Uncertainty-Aware Solar Forecasts ({split_name.title()} Set)", fontsize=13, fontweight="bold")
    plt.legend(loc="upper right", frameon=True)
    plt.tight_layout()
    plt.savefig(output_dir / f"{split_name}_prediction_intervals.png", dpi=200)
    plt.close()

    # 2. Interval Width vs Generation Level
    plt.figure(figsize=(8, 5))
    interval_width = q90 - q10
    plt.scatter(y_true, interval_width, alpha=0.35, color="#756bb1", edgecolors="none", s=25)
    plt.xlabel("Actual Generation (kW)", fontsize=11)
    plt.ylabel("80% Prediction Interval Width (q90 - q10) [kW]", fontsize=11)
    plt.title("Forecast Uncertainty vs. Generation Level", fontsize=12, fontweight="bold")
    plt.tight_layout()
    plt.savefig(output_dir / f"{split_name}_interval_width_vs_generation.png", dpi=200)
    plt.close()

    # 3. Median Residuals Distribution
    residuals = y_true - q50
    plt.figure(figsize=(9, 4.5))
    sns.histplot(residuals, kde=True, bins=40, color="#31a354")
    plt.axvline(0, color="red", linestyle=":", linewidth=1.5, label="Zero Error")
    plt.title(f"Median Forecast Residual Distribution ({split_name.title()})", fontsize=12, fontweight="bold")
    plt.xlabel("Residual (Actual - Median Forecast) [kW]", fontsize=11)
    plt.ylabel("Frequency", fontsize=11)
    plt.legend()
    plt.tight_layout()
    plt.savefig(output_dir / f"{split_name}_median_residuals.png", dpi=200)
    plt.close()


# ----------------------------------------------------------------------
# 8. End-to-End Pipeline Execution
# ----------------------------------------------------------------------
def run_quantile_pipeline(
    data_path: str = "data.csv",
    time_col: str | None = None,
    target_col: str | None = None,
    horizon: int = 24,
    output_dir: str = "quantile_output",
) -> None:
    print("=" * 75)
    print(" SolarSaathi - Uncertainty-Aware Solar Generation Quantile Pipeline")
    print("=" * 75)

    # 1. Inspect dataset
    raw_df, t_col, tgt_col, candidate_cols = load_and_inspect_dataset(data_path, target_col, time_col)

    # 2. Clean & engineer features
    clean_df, num_cols, cat_cols = clean_and_engineer_features(
        raw_df, t_col, tgt_col, candidate_cols, forecast_horizon=horizon
    )

    # 3. Chronological split
    train_df, val_df, test_df = chronological_split(clean_df)

    # 4. Train Quantile Models (q10, q50, q90)
    bundle = train_quantile_pipeline(
        train_df=train_df,
        val_df=val_df,
        target_col=tgt_col,
        numeric_features=num_cols,
        categorical_features=cat_cols,
        quantiles=[0.10, 0.50, 0.90],
    )

    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    # 5. Evaluate on Validation and Test Sets
    evaluation_summary = {}

    for split_name, split_df in [("validation", val_df), ("test", test_df)]:
        split_dir = out_path / split_name
        split_dir.mkdir(parents=True, exist_ok=True)

        y_true = split_df[tgt_col].values
        q10, q50, q90, diag = predict_and_validate_quantiles(
            bundle=bundle,
            df=split_df,
            feature_cols=num_cols + cat_cols,
        )

        metrics = evaluate_quantiles(y_true, q10, q50, q90, diag)
        evaluation_summary[split_name] = metrics

        # Save predictions CSV
        pred_df = pd.DataFrame({
            t_col: split_df[t_col],
            "actual_kw": np.round(y_true, 4),
            "q10_lower_kw": np.round(q10, 4),
            "q50_median_kw": np.round(q50, 4),
            "q90_upper_kw": np.round(q90, 4),
            "interval_width_kw": np.round(q90 - q10, 4),
            "is_covered": (y_true >= q10) & (y_true <= q90),
        })
        pred_df.to_csv(split_dir / "predictions.csv", index=False)

        # Save metrics JSON
        with open(split_dir / "metrics.json", "w") as f:
            json.dump(metrics, f, indent=2)

        # Save Visualizations
        generate_visualizations(
            df=split_df,
            y_true=y_true,
            q10=q10,
            q50=q50,
            q90=q90,
            time_col=t_col,
            output_dir=split_dir,
            split_name=split_name,
        )

        print(f"\n[UNCERTAINTY EVALUATION] {split_name.upper()} SET:")
        for k, v in metrics.items():
            print(f"  {k}: {v}")
        print(f"  Saved artifacts to: {split_dir}")

    # 6. Save Model Bundle
    model_artifact_path = out_path / "solar_quantile_pipeline.joblib"
    metadata = {
        "time_col": t_col,
        "target_col": tgt_col,
        "numeric_features": num_cols,
        "categorical_features": cat_cols,
        "quantiles": [0.10, 0.50, 0.90],
        "trained_timestamp": datetime.now().isoformat(),
        "metrics": evaluation_summary,
    }
    joblib.dump({"bundle": bundle, "metadata": metadata}, model_artifact_path)
    print(f"\n[SAVE] Quantile model pipeline saved to: {model_artifact_path}")
    print("[SUCCESS] Quantile Regression pipeline completed successfully.")


# ----------------------------------------------------------------------
# 9. Reusable Prediction Function for FastAPI Integration
# ----------------------------------------------------------------------
_CACHED_QUANTILE_BUNDLE = None

def predict_solar_quantiles(
    input_data: dict | list[dict] | pd.DataFrame,
    model_path: str = "quantile_output/solar_quantile_pipeline.joblib",
) -> list[dict[str, float]]:
    """Reusable inference interface for backend / FastAPI integration.
    Returns estimated lower (10th), median (50th), and upper (90th) percentiles
    along with estimated prediction interval width in kW.

    Parameters:
        input_data: Feature dictionary (single sample), list of dicts, or pandas DataFrame.
        model_path: Path to the saved joblib pipeline bundle.

    Returns:
        List of dicts: [{'q10_kw': ..., 'q50_kw': ..., 'q90_kw': ..., 'interval_width_kw': ...}, ...]
    """
    global _CACHED_QUANTILE_BUNDLE
    if _CACHED_QUANTILE_BUNDLE is None:
        if not os.path.exists(model_path):
            raise FileNotFoundError(f"Trained model artifact not found at '{model_path}'. Run training first.")
        _CACHED_QUANTILE_BUNDLE = joblib.load(model_path)

    bundle = _CACHED_QUANTILE_BUNDLE["bundle"]
    preprocessor = bundle["preprocessor"]
    models = bundle["models"]
    expected_cols = bundle["numeric_features"] + bundle["categorical_features"]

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

    X_trans = preprocessor.transform(df_input[expected_cols])
    raw_q10 = models["q10"].predict(X_trans)
    raw_q50 = models["q50"].predict(X_trans)
    raw_q90 = models["q90"].predict(X_trans)

    # Monotonic rearrangement & non-negativity
    stacked = np.column_stack([raw_q10, raw_q50, raw_q90])
    sorted_q = np.sort(stacked, axis=1)
    sorted_q = np.clip(sorted_q, a_min=0.0, a_max=None)

    results = []
    for row in sorted_q:
        q10_val, q50_val, q90_val = round(float(row[0]), 4), round(float(row[1]), 4), round(float(row[2]), 4)
        results.append({
            "q10_kw": q10_val,
            "q50_kw": q50_val,
            "q90_kw": q90_val,
            "interval_width_kw": round(q90_val - q10_val, 4),
        })

    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SolarSaathi Quantile Regression Pipeline")
    parser.add_argument("--data", type=str, default="data.csv", help="Path to solar dataset CSV.")
    parser.add_argument("--time-col", type=str, default=None, help="Name of timestamp column.")
    parser.add_argument("--target", type=str, default=None, help="Name of target solar generation column.")
    parser.add_argument("--horizon", type=int, default=24, help="Forecast horizon in time steps.")
    parser.add_argument("--output", type=str, default="quantile_output", help="Directory to save outputs and artifacts.")
    args = parser.parse_args()

    run_quantile_pipeline(
        data_path=args.data,
        time_col=args.time_col,
        target_col=args.target,
        horizon=args.horizon,
        output_dir=args.output,
    )
