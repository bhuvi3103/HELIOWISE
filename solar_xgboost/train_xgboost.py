#!/usr/bin/env python3
"""SolarSaathi - Solar Energy Generation XGBoost Regression Pipeline
Specialised for rooftop solar power forecasting with gradient boosting,
leakage-free rolling statistics, time-aware tuning, and early stopping.

Author: Senior Machine Learning Engineer - Renewable Energy Forecasting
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
import xgboost as xgb

from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.compose import ColumnTransformer
from sklearn.model_selection import ParameterGrid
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

    # 3. Identify available initial predictors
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

    # Cloud cover dynamics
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
    generation_kw = (ghi / 1000.0) * rated_capacity_kw * temp_derate * np.random.normal(1.0, 0.03, size=len(timestamps))
    generation_kw = np.maximum(0.0, np.round(generation_kw, 3))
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
    - Adds cyclic time features: sin_hour, cos_hour, month, day_of_year, day_of_week
    - Adds daylight binary indicator
    - Adds leakage-free autoregressive lag features (lag >= forecast_horizon)
    - Adds leakage-free rolling statistics (rolling mean, rolling std, rolling max computed strictly over historical observations)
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
    try:
        day_of_week = cleaned[time_col].dt.day_of_week
    except AttributeError:
        day_of_week = cleaned[time_col].dt.dayofweek

    # Cyclic hour transformation (smooth continuous periodic curve)
    cleaned["sin_hour"] = np.round(np.sin(2 * np.pi * hours / 24.0), 4)
    cleaned["cos_hour"] = np.round(np.cos(2 * np.pi * hours / 24.0), 4)
    cleaned["month"] = months
    cleaned["day_of_year"] = day_of_year
    cleaned["day_of_week"] = day_of_week

    # Daylight indicator (6:00 to 18:00 proxy)
    cleaned["is_daylight"] = ((hours >= 6) & (hours <= 18)).astype(int)

    # Leakage-Free Autoregressive Lag Features
    # Any prediction for step t+h can only access data available up to time t.
    # Therefore, lag features must be shifted by at least `forecast_horizon`.
    if len(cleaned) > (forecast_horizon + 48):
        # Base historical generation shifted by forecast horizon
        past_target = cleaned[target_col].shift(forecast_horizon)
        cleaned[f"target_lag_{forecast_horizon}h"] = past_target
        cleaned[f"target_lag_{forecast_horizon + 24}h"] = cleaned[target_col].shift(forecast_horizon + 24)

        # Leakage-Free Rolling Statistics computed over the shifted history
        cleaned["rolling_mean_24h"] = np.round(past_target.rolling(window=24, min_periods=1).mean(), 4)
        cleaned["rolling_std_24h"] = np.round(past_target.rolling(window=24, min_periods=1).std().fillna(0.0), 4)
        cleaned["rolling_max_24h"] = np.round(past_target.rolling(window=24, min_periods=1).max(), 4)

        # Drop initial rows with NaNs from shifting
        cleaned = cleaned.dropna().reset_index(drop=True)

    # Separate numeric vs categorical features
    exclude_cols = {time_col, target_col}
    all_features = [c for c in cleaned.columns if c not in exclude_cols]

    numeric_features = [c for c in all_features if pd.api.types.is_numeric_dtype(cleaned[c])]
    categorical_features = [c for c in all_features if not pd.api.types.is_numeric_dtype(cleaned[c])]

    print(f"[INFO] Engineered Numerical Features ({len(numeric_features)}): {numeric_features}")
    print(f"[INFO] Engineered Categorical Features ({len(categorical_features)}): {categorical_features}")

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
# 4. Hyperparameter Tuning with Time-Aware Validation & Early Stopping
# ----------------------------------------------------------------------
def tune_xgboost_hyperparameters(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray,
    early_stopping_rounds: int = 15,
) -> dict:
    """Tuning key gradient boosting hyperparameters using chronological validation:
    - learning_rate (eta): gradient step shrinkage
    - max_depth: tree depth for interaction complexity
    - subsample: row subsampling to reduce variance
    - colsample_bytree: feature subsampling per tree
    Leverages early stopping on the validation set to prevent overfitting and cut unnecessary compute.
    """
    param_grid = {
        "learning_rate": [0.03, 0.08, 0.15],
        "max_depth": [4, 6],
        "subsample": [0.85, 1.0],
        "colsample_bytree": [0.85, 1.0],
    }

    best_mae = float("inf")
    best_params = None

    print(f"[TUNING] Evaluating {len(list(ParameterGrid(param_grid)))} hyperparameter configurations with early stopping...")

    for params in ParameterGrid(param_grid):
        model = xgb.XGBRegressor(
            n_estimators=300,
            learning_rate=params["learning_rate"],
            max_depth=params["max_depth"],
            subsample=params["subsample"],
            colsample_bytree=params["colsample_bytree"],
            early_stopping_rounds=early_stopping_rounds,
            eval_metric="mae",
            random_state=42,
            n_jobs=-1,
        )
        model.fit(
            X_train,
            y_train,
            eval_set=[(X_val, y_val)],
            verbose=False,
        )
        val_preds = model.predict(X_val)
        val_mae = mean_absolute_error(y_val, val_preds)

        if val_mae < best_mae:
            best_mae = val_mae
            best_params = params
            best_iteration = model.best_iteration

    print(f"[TUNING] Optimal Hyperparameters: {best_params} (Best Trees: {best_iteration}, Val MAE: {round(best_mae, 4)} kW)")
    return best_params, best_iteration


# ----------------------------------------------------------------------
# 5. Build, Train and Persist XGBoost Pipeline
# ----------------------------------------------------------------------
def train_xgboost_pipeline(
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    target_col: str,
    numeric_features: list[str],
    categorical_features: list[str],
    tune_params: bool = True,
) -> tuple[dict, dict]:
    """Builds preprocessing transformer and trains XGBoost with early stopping."""
    transformers = []
    if numeric_features:
        transformers.append(("num", StandardScaler(), numeric_features))
    if categorical_features:
        transformers.append(("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), categorical_features))

    preprocessor = ColumnTransformer(transformers=transformers, remainder="drop")

    feature_cols = numeric_features + categorical_features
    X_train_raw = train_df[feature_cols]
    y_train = train_df[target_col].values

    X_val_raw = val_df[feature_cols]
    y_val = val_df[target_col].values

    # Fit preprocessor on train only
    X_train_trans = preprocessor.fit_transform(X_train_raw)
    X_val_trans = preprocessor.transform(X_val_raw)

    if tune_params:
        best_params, best_iter = tune_xgboost_hyperparameters(X_train_trans, y_train, X_val_trans, y_val)
    else:
        best_params = {"learning_rate": 0.08, "max_depth": 5, "subsample": 0.85, "colsample_bytree": 0.85}
        best_iter = 150

    # Train final XGBoost model with early stopping
    xgb_model = xgb.XGBRegressor(
        n_estimators=max(100, best_iter + 20),
        learning_rate=best_params["learning_rate"],
        max_depth=best_params["max_depth"],
        subsample=best_params["subsample"],
        colsample_bytree=best_params["colsample_bytree"],
        early_stopping_rounds=15,
        eval_metric="mae",
        random_state=42,
        n_jobs=-1,
    )

    print("[TRAIN] Fitting final XGBoost model with early stopping on validation set...")
    xgb_model.fit(
        X_train_trans,
        y_train,
        eval_set=[(X_val_trans, y_val)],
        verbose=False,
    )
    print(f"[TRAIN] Final model converged at iteration {xgb_model.best_iteration}.")

    pipeline_bundle = {
        "preprocessor": preprocessor,
        "model": xgb_model,
        "feature_cols": feature_cols,
        "numeric_features": numeric_features,
        "categorical_features": categorical_features,
        "target_col": target_col,
    }

    return pipeline_bundle, best_params


# ----------------------------------------------------------------------
# 6. Evaluation & Solar Metrics
# ----------------------------------------------------------------------
def evaluate_split(
    pipeline_bundle: dict,
    df: pd.DataFrame,
    target_col: str,
    feature_cols: list[str],
    capacity_kw: float | None = None,
) -> tuple[np.ndarray, dict[str, float]]:
    """Calculates MAE, RMSE, nRMSE, R², and Daylight metrics."""
    preprocessor = pipeline_bundle["preprocessor"]
    model = pipeline_bundle["model"]

    X = df[feature_cols]
    y_true = df[target_col].values

    X_trans = preprocessor.transform(X)
    y_pred_raw = model.predict(X_trans)

    # Physical post-processing: rooftop generation >= 0
    y_pred = np.clip(y_pred_raw, a_min=0.0, a_max=None)

    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
    r2 = float(r2_score(y_true, y_pred))

    ref_capacity = capacity_kw if capacity_kw else (float(np.max(y_true)) if np.max(y_true) > 0 else 1.0)
    nrmse = float(rmse / ref_capacity)

    # Daylight metrics (evaluating when solar generation is actively positive)
    daylight_mask = y_true > 0.01
    if np.any(daylight_mask):
        daylight_mae = float(mean_absolute_error(y_true[daylight_mask], y_pred[daylight_mask]))
        daylight_rmse = float(np.sqrt(mean_squared_error(y_true[daylight_mask], y_pred[daylight_mask])))
    else:
        daylight_mae = 0.0
        daylight_rmse = 0.0

    metrics = {
        "MAE_kW": round(mae, 4),
        "RMSE_kW": round(rmse, 4),
        "nRMSE": round(nrmse, 4),
        "R2_Score": round(r2, 4),
        "Daylight_MAE_kW": round(daylight_mae, 4),
        "Daylight_RMSE_kW": round(daylight_rmse, 4),
        "Sample_Count": int(len(y_true)),
    }
    return y_pred, metrics


# ----------------------------------------------------------------------
# 7. Feature Importance Analysis & Visualizations
# ----------------------------------------------------------------------
def extract_feature_importances(pipeline_bundle: dict) -> pd.Series:
    """Extracts Gain-based feature importances from the trained XGBoost model."""
    model = pipeline_bundle["model"]
    preprocessor = pipeline_bundle["preprocessor"]
    num_cols = pipeline_bundle["numeric_features"]
    cat_cols = pipeline_bundle["categorical_features"]

    feature_names = list(num_cols)
    if cat_cols:
        cat_encoder = preprocessor.named_transformers_["cat"]
        feature_names.extend(cat_encoder.get_feature_names_out(cat_cols).tolist())

    # Get feature importances by gain (relative contribution of each feature to model accuracy)
    booster = model.get_booster()
    score_dict = booster.get_score(importance_type="gain")

    # Map internal f0, f1 names to actual feature names
    importances = {}
    for i, name in enumerate(feature_names):
        f_key = f"f{i}"
        importances[name] = score_dict.get(f_key, 0.0)

    importance_series = pd.Series(importances).sort_values(ascending=False)
    # Normalize to relative percentages
    total = importance_series.sum()
    if total > 0:
        importance_series = importance_series / total

    return importance_series


def generate_visualizations(
    df: pd.DataFrame,
    y_pred: np.ndarray,
    time_col: str,
    target_col: str,
    importance_series: pd.Series,
    output_dir: Path,
    split_name: str,
) -> None:
    """Generates all required visualisations:
    1. Actual vs Predicted time-series overlay
    2. Residual error distribution and residual vs predicted plot
    3. Feature importance horizontal bar chart (Gain-based)
    4. Actual vs Predicted parity scatter plot
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid", palette="muted")
    y_true = df[target_col].values
    residuals = y_true - y_pred

    # 1. Actual vs Predicted Time Series (Zoomed 7-10 days for scannability)
    display_rows = min(len(df), 24 * 7)
    plt.figure(figsize=(14, 5))
    plt.plot(df[time_col].iloc[:display_rows], y_true[:display_rows], label="Actual Solar Generation (kW)", color="#1f77b4", linewidth=2.0)
    plt.plot(df[time_col].iloc[:display_rows], y_pred[:display_rows], label="XGBoost Predicted (kW)", color="#d62728", linestyle="--", linewidth=1.8)
    plt.xlabel("Timestamp", fontsize=11)
    plt.ylabel("Solar Generation (kW)", fontsize=11)
    plt.title(f"SolarSaathi: Actual vs. XGBoost Forecasts ({split_name.title()} Set)", fontsize=13, fontweight="bold")
    plt.legend(frameon=True)
    plt.tight_layout()
    plt.savefig(output_dir / f"{split_name}_actual_vs_predicted.png", dpi=200)
    plt.close()

    # 2. Residual Distribution and Residual vs Predicted Plot
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
    sns.histplot(residuals, kde=True, bins=40, ax=ax1, color="#e377c2")
    ax1.axvline(0, color="red", linestyle=":", linewidth=1.5, label="Zero Error")
    ax1.set_title(f"Residual Error Distribution ({split_name.title()})", fontsize=12, fontweight="bold")
    ax1.set_xlabel("Residual (Actual - Predicted) [kW]")
    ax1.legend()

    ax2.scatter(y_pred, residuals, alpha=0.35, color="#8c564b", edgecolors="none", s=25)
    ax2.axhline(0, color="red", linestyle=":", linewidth=1.5)
    ax2.set_title("Residuals vs. Predicted Values", fontsize=12, fontweight="bold")
    ax2.set_xlabel("Predicted Generation (kW)")
    ax2.set_ylabel("Residual (kW)")
    plt.tight_layout()
    plt.savefig(output_dir / f"{split_name}_residual_analysis.png", dpi=200)
    plt.close()

    # 3. Feature Importance Bar Chart (Gain)
    plt.figure(figsize=(10, max(4, len(importance_series) * 0.35)))
    importance_series.sort_values(ascending=True).plot(kind="barh", color="#d62728")
    plt.title("XGBoost Feature Importance (Gain-based Contribution)", fontsize=12, fontweight="bold")
    plt.xlabel("Relative Gain Score")
    plt.tight_layout()
    plt.savefig(output_dir / "feature_importance.png", dpi=200)
    plt.close()

    # 4. Parity Scatter Plot (Actual vs Predicted)
    plt.figure(figsize=(6, 6))
    max_val = max(np.max(y_true), np.max(y_pred)) * 1.05
    plt.scatter(y_true, y_pred, alpha=0.35, color="#bcbd22", edgecolors="none", s=20)
    plt.plot([0, max_val], [0, max_val], color="red", linestyle="--", linewidth=1.5, label="Ideal (y = x)")
    plt.xlabel("Actual Generation (kW)", fontsize=11)
    plt.ylabel("Predicted Generation (kW)", fontsize=11)
    plt.title(f"Parity Plot: Actual vs. Predicted ({split_name.title()})", fontsize=12, fontweight="bold")
    plt.xlim(0, max_val)
    plt.ylim(0, max_val)
    plt.legend()
    plt.tight_layout()
    plt.savefig(output_dir / f"{split_name}_parity_scatter.png", dpi=200)
    plt.close()


# ----------------------------------------------------------------------
# 8. End-to-End Pipeline Execution
# ----------------------------------------------------------------------
def run_xgboost_pipeline(
    data_path: str = "data.csv",
    time_col: str | None = None,
    target_col: str | None = None,
    horizon: int = 24,
    tune_params: bool = True,
    output_dir: str = "xgboost_output",
) -> None:
    print("=" * 70)
    print(" SolarSaathi - Solar Energy Generation XGBoost Pipeline")
    print("=" * 70)

    # 1. Inspect dataset
    raw_df, t_col, tgt_col, candidate_cols = load_and_inspect_dataset(data_path, target_col, time_col)

    # 2. Clean & engineer features
    clean_df, num_cols, cat_cols = clean_and_engineer_features(
        raw_df, t_col, tgt_col, candidate_cols, forecast_horizon=horizon
    )

    # 3. Chronological split
    train_df, val_df, test_df = chronological_split(clean_df)

    # 4. Train pipeline with time-aware tuning and early stopping
    pipeline_bundle, best_params = train_xgboost_pipeline(
        train_df=train_df,
        val_df=val_df,
        target_col=tgt_col,
        numeric_features=num_cols,
        categorical_features=cat_cols,
        tune_params=tune_params,
    )

    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    # 5. Extract Feature Importance
    importance_series = extract_feature_importances(pipeline_bundle)
    print("\n[XGBOOST FEATURE GAIN RANKINGS]:")
    for rank, (feat, score) in enumerate(importance_series.items(), start=1):
        print(f"  {rank:2d}. {feat:<25}: {score:.4f}")

    # 6. Evaluate on Validation and Test Splits
    evaluation_summary = {}

    for split_name, split_df in [("validation", val_df), ("test", test_df)]:
        split_dir = out_path / split_name
        split_dir.mkdir(parents=True, exist_ok=True)

        y_pred, metrics = evaluate_split(
            pipeline_bundle=pipeline_bundle,
            df=split_df,
            target_col=tgt_col,
            feature_cols=num_cols + cat_cols,
        )
        evaluation_summary[split_name] = metrics

        # Save predictions CSV
        pred_df = pd.DataFrame({
            t_col: split_df[t_col],
            "actual_kw": split_df[tgt_col],
            "predicted_kw": np.round(y_pred, 4),
            "residual_kw": np.round(split_df[tgt_col] - y_pred, 4),
        })
        pred_df.to_csv(split_dir / "predictions.csv", index=False)

        # Save metrics JSON
        with open(split_dir / "metrics.json", "w") as f:
            json.dump(metrics, f, indent=2)

        # Save Visualizations
        generate_visualizations(
            df=split_df,
            y_pred=y_pred,
            time_col=t_col,
            target_col=tgt_col,
            importance_series=importance_series,
            output_dir=split_dir,
            split_name=split_name,
        )

        print(f"\n[METRICS] {split_name.upper()} SET:")
        for k, v in metrics.items():
            print(f"  {k}: {v}")
        print(f"  Saved outputs to: {split_dir}")

    # 7. Persist Model Bundle
    model_artifact_path = out_path / "solar_xgboost_pipeline.joblib"
    metadata = {
        "time_col": t_col,
        "target_col": tgt_col,
        "numeric_features": num_cols,
        "categorical_features": cat_cols,
        "best_hyperparameters": best_params,
        "feature_importances": importance_series.to_dict(),
        "trained_timestamp": datetime.now().isoformat(),
        "metrics": evaluation_summary,
    }
    joblib.dump({"pipeline_bundle": pipeline_bundle, "metadata": metadata}, model_artifact_path)
    print(f"\n[SAVE] Model & Preprocessing pipeline saved to: {model_artifact_path}")
    print("[SUCCESS] XGBoost training and evaluation completed successfully.")


# ----------------------------------------------------------------------
# 9. Reusable Prediction Function for FastAPI Integration
# ----------------------------------------------------------------------
_CACHED_XGB_BUNDLE = None

def predict_solar_xgb(
    input_data: dict | list[dict] | pd.DataFrame,
    model_path: str = "xgboost_output/solar_xgboost_pipeline.joblib",
) -> list[float]:
    """Reusable prediction interface for backend / FastAPI integration.
    Safely handles invalid input, missing features, and unexpected values.

    Parameters:
        input_data: Feature dictionary (single sample), list of dicts, or pandas DataFrame.
        model_path: Path to the saved joblib pipeline bundle.

    Returns:
        List of forecasted solar generation values in kW.
    """
    global _CACHED_XGB_BUNDLE
    if _CACHED_XGB_BUNDLE is None:
        if not os.path.exists(model_path):
            raise FileNotFoundError(f"Trained model artifact not found at '{model_path}'. Run training first.")
        _CACHED_XGB_BUNDLE = joblib.load(model_path)

    bundle = _CACHED_XGB_BUNDLE["pipeline_bundle"]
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
        if "day_of_week" in expected_cols and "day_of_week" not in df_input.columns:
            df_input["day_of_week"] = ts.dt.dayofweek
        if "is_daylight" in expected_cols and "is_daylight" not in df_input.columns:
            df_input["is_daylight"] = ((ts.dt.hour >= 6) & (ts.dt.hour <= 18)).astype(int)

    # Safe handling of missing lag or rolling statistics
    for col in expected_cols:
        if col not in df_input.columns:
            if any(k in col for k in ("lag", "rolling")):
                df_input[col] = 0.0
            else:
                raise ValueError(f"Missing required predictor column: '{col}'")

    # Safe handling of module temperature
    if "module_temp_c" in expected_cols and ("module_temp_c" not in df_input.columns or df_input["module_temp_c"].isna().any()):
        if "ambient_temp_c" in df_input.columns and "ghi_w_m2" in df_input.columns:
            df_input["module_temp_c"] = df_input["ambient_temp_c"] + (df_input["ghi_w_m2"] / 800.0) * 25.0

    X_trans = preprocessor.transform(df_input[expected_cols])
    raw_preds = model.predict(X_trans)
    clean_preds = np.clip(raw_preds, a_min=0.0, a_max=None)
    return [round(float(p), 4) for p in clean_preds]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SolarSaathi XGBoost Regressor Pipeline")
    parser.add_argument("--data", type=str, default="data.csv", help="Path to solar dataset CSV.")
    parser.add_argument("--time-col", type=str, default=None, help="Name of timestamp column.")
    parser.add_argument("--target", type=str, default=None, help="Name of target solar generation column.")
    parser.add_argument("--horizon", type=int, default=24, help="Forecast horizon in time steps.")
    parser.add_argument("--no-tune", action="store_true", help="Skip tuning and use default hyperparameters.")
    parser.add_argument("--output", type=str, default="xgboost_output", help="Directory to save outputs and artifacts.")
    args = parser.parse_args()

    run_xgboost_pipeline(
        data_path=args.data,
        time_col=args.time_col,
        target_col=args.target,
        horizon=args.horizon,
        tune_params=not args.no_tune,
        output_dir=args.output,
    )
