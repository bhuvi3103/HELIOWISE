#!/usr/bin/env python3
"""SolarSaathi - Solar Energy Generation Linear Regression Forecasting Model
Specialised for rooftop solar power forecasting with weather and solar irradiance features.

Author: Senior Machine Learning Engineer - Renewable Energy Forecasting
"""

import os
import sys
import json
import argparse
from pathlib import Path
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import joblib

from sklearn.linear_model import LinearRegression, Ridge
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score


# ----------------------------------------------------------------------
# 1. Dataset Loading & Inspection
# ----------------------------------------------------------------------
def load_and_inspect_dataset(
    path: str,
    target_col: str | None = None,
    time_col: str | None = None,
) -> tuple[pd.DataFrame, str, str, list[str]]:
    """Loads dataset from CSV and inspects column structure.
    If the file does not exist, generates a physically-grounded synthetic rooftop solar dataset.

    Returns:
        (df, detected_time_col, detected_target_col, feature_cols)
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

    # 2. Detect or validate target column (actual solar generation in kW or kWh)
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
            # Fallback to last numeric column
            numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
            if numeric_cols:
                detected_target_col = numeric_cols[-1]

    if not detected_target_col:
        raise ValueError("Could not identify the target solar generation column. Please provide --target.")

    # 3. Identify input feature columns (all columns except timestamp and target)
    candidate_features = [c for c in df.columns if c not in (detected_time_col, detected_target_col)]
    if not candidate_features:
        print("[WARN] No exogenous feature columns found in dataset. Creating cyclic calendar features (hour, day_of_year)...")
        # Ensure timestamp is parsed to create temporal features
        df[detected_time_col] = pd.to_datetime(df[detected_time_col], errors="coerce")
        df["hour_of_day"] = df[detected_time_col].dt.hour
        df["day_of_year"] = df[detected_time_col].dt.dayofyear
        candidate_features = ["hour_of_day", "day_of_year"]

    print(f"[INFO] Verified Timestamp Column : '{detected_time_col}'")
    print(f"[INFO] Verified Target Column    : '{detected_target_col}'")
    print(f"[INFO] Identified Feature Columns: {candidate_features}")

    return df, detected_time_col, detected_target_col, candidate_features


def generate_synthetic_solar_data(
    days: int = 90,
    freq: str = "1h",
    rated_capacity_kw: float = 5.0,
    random_seed: int = 42,
) -> pd.DataFrame:
    """Generates a synthetic solar rooftop dataset following real physical photovoltaic principles:
    - Diurnal solar geometry (Solar zenith angle, Global Horizontal Irradiance GHI)
    - Direct Normal Irradiance (DNI) and Diffuse Horizontal Irradiance (DHI)
    - Ambient temperature and module temperature (negative temperature derating)
    - Cloud cover attenuation and relative humidity
    - Zero nighttime generation physics
    """
    np.random.seed(random_seed)
    end_date = datetime.now().replace(minute=0, second=0, microsecond=0)
    timestamps = pd.date_range(end=end_date, periods=days * 24, freq=freq)
    hour = timestamps.hour.values
    day_of_year = getattr(timestamps, "day_of_year", getattr(timestamps, "dayofyear", None)).values

    # 1. Solar Zenith Angle proxy & Clear-sky GHI (W/m^2)
    # Peak at solar noon (~12-13h), strictly 0 at night (hour < 6 or hour > 18)
    daylight = (hour >= 6) & (hour <= 18)
    solar_elevation_proxy = np.zeros(len(timestamps))
    solar_elevation_proxy[daylight] = np.sin((hour[daylight] - 6) / 12.0 * np.pi)

    # Seasonal variation factor
    seasonal_factor = 0.85 + 0.15 * np.cos((day_of_year - 172) / 365.0 * 2 * np.pi)
    clear_sky_ghi = solar_elevation_proxy * 1000.0 * seasonal_factor  # Max ~1000 W/m^2

    # 2. Cloud cover & Weather features
    # Smooth cloud dynamics
    cloud_noise = np.random.beta(a=2, b=5, size=len(timestamps))
    cloud_cover_pct = np.clip(cloud_noise * 100.0, 0.0, 100.0)

    # Cloud attenuation on irradiance
    cloud_transmittance = 1.0 - 0.75 * (cloud_cover_pct / 100.0) ** 1.5
    ghi = clear_sky_ghi * cloud_transmittance
    dni = np.maximum(0.0, (ghi - 150.0 * (1 - cloud_transmittance)) * (solar_elevation_proxy > 0.1))
    dhi = np.maximum(0.0, ghi - dni * solar_elevation_proxy)

    # Ambient Temperature (°C) - daily sinusoidal wave peaking at ~15:00
    temp_base = 24.0 + 8.0 * np.sin((hour - 9) / 24.0 * 2 * np.pi)
    ambient_temp = temp_base + np.random.normal(0, 1.5, size=len(timestamps))

    # Relative Humidity (%) - inversely related to temperature
    relative_humidity = np.clip(85.0 - (ambient_temp - 20.0) * 2.5 + np.random.normal(0, 3.0, size=len(timestamps)), 20.0, 98.0)

    # Module Temperature (°C): T_mod = T_amb + GHI * NOCT_factor
    module_temp = ambient_temp + (ghi / 800.0) * 25.0

    # 3. Solar Power Generation (kW)
    # Photovoltaic conversion with negative temperature coefficient (-0.4%/°C above 25°C)
    temp_derate = 1.0 - 0.004 * np.maximum(0.0, module_temp - 25.0)
    system_efficiency = 0.18 * 0.95  # Module efficiency * inverter/wiring efficiency
    # Generation = (GHI / 1000) * Capacity * Derate + minor measurement noise
    generation_kw = (ghi / 1000.0) * rated_capacity_kw * temp_derate * np.random.normal(1.0, 0.03, size=len(timestamps))
    generation_kw = np.maximum(0.0, np.round(generation_kw, 3))
    # Force strictly 0 during night hours
    generation_kw[~daylight] = 0.0

    df_synth = pd.DataFrame({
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
    return df_synth


# ----------------------------------------------------------------------
# 2. Data Cleaning & Preprocessing
# ----------------------------------------------------------------------
def clean_and_preprocess_data(
    df: pd.DataFrame,
    time_col: str,
    target_col: str,
    feature_cols: list[str],
) -> tuple[pd.DataFrame, list[str], list[str]]:
    """Performs rigorous data cleaning:
    - Parses timestamps and sorts chronologically
    - Removes duplicate timestamps
    - Validates physical bounds (e.g. generation >= 0, irradiance >= 0)
    - Imputes missing readings
    - Categorizes features into numeric and categorical
    """
    cleaned = df.copy()

    # Parse timestamps
    cleaned[time_col] = pd.to_datetime(cleaned[time_col], errors="coerce")
    initial_rows = len(cleaned)
    cleaned = cleaned.dropna(subset=[time_col])
    if len(cleaned) < initial_rows:
        print(f"[CLEAN] Dropped {initial_rows - len(cleaned)} rows with unparseable timestamps.")

    # Sort chronologically (critical for time series)
    cleaned = cleaned.sort_values(by=time_col).reset_index(drop=True)

    # Remove duplicate timestamps (keeping the latest recorded measurement)
    dup_count = cleaned.duplicated(subset=[time_col]).sum()
    if dup_count > 0:
        print(f"[CLEAN] Removing {dup_count} duplicate timestamp records (keeping latest).")
        cleaned = cleaned.drop_duplicates(subset=[time_col], keep="last").reset_index(drop=True)

    # Clean target: ensure numeric and physical non-negativity
    cleaned[target_col] = pd.to_numeric(cleaned[target_col], errors="coerce")
    cleaned[target_col] = cleaned[target_col].ffill().bfill()
    cleaned[target_col] = cleaned[target_col].clip(lower=0.0)

    # Separate numeric vs categorical features
    numeric_features = []
    categorical_features = []

    for col in feature_cols:
        if col not in cleaned.columns:
            continue
        if pd.api.types.is_numeric_dtype(cleaned[col]):
            cleaned[col] = pd.to_numeric(cleaned[col], errors="coerce")
            # Fill missing values via forward then backward fill
            cleaned[col] = cleaned[col].ffill().bfill()
            # Non-negative physical clipping for solar irradiance / humidity
            low = col.lower()
            if any(k in low for k in ("ghi", "dni", "dhi", "irradiance", "radiation", "humidity", "cloud")):
                cleaned[col] = cleaned[col].clip(lower=0.0)
            numeric_features.append(col)
        else:
            cleaned[col] = cleaned[col].astype(str).fillna("unknown")
            categorical_features.append(col)

    print(f"[INFO] Numerical features ({len(numeric_features)}): {numeric_features}")
    print(f"[INFO] Categorical features ({len(categorical_features)}): {categorical_features}")

    return cleaned, numeric_features, categorical_features


# ----------------------------------------------------------------------
# 3. Chronological Train / Validation / Test Split (Leakage-Free)
# ----------------------------------------------------------------------
def chronological_split(
    df: pd.DataFrame,
    train_ratio: float = 0.70,
    val_ratio: float = 0.15,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Splits time series chronologically without shuffling to prevent target
    and temporal lookahead leakage.
    """
    n = len(df)
    train_end = int(n * train_ratio)
    val_end = train_end + int(n * val_ratio)

    train_df = df.iloc[:train_end].copy().reset_index(drop=True)
    val_df = df.iloc[train_end:val_end].copy().reset_index(drop=True)
    test_df = df.iloc[val_end:].copy().reset_index(drop=True)

    print(f"[SPLIT] Chronological partitioning:")
    print(f"  Train : {len(train_df)} observations ({train_df.iloc[0]['timestamp']} to {train_df.iloc[-1]['timestamp']})")
    print(f"  Val   : {len(val_df)} observations ({val_df.iloc[0]['timestamp']} to {val_df.iloc[-1]['timestamp']})")
    print(f"  Test  : {len(test_df)} observations ({test_df.iloc[0]['timestamp']} to {test_df.iloc[-1]['timestamp']})")

    return train_df, val_df, test_df


# ----------------------------------------------------------------------
# 4. Pipeline Construction & Model Training
# ----------------------------------------------------------------------
def build_and_train_pipeline(
    train_df: pd.DataFrame,
    target_col: str,
    numeric_features: list[str],
    categorical_features: list[str],
    regularization: str = "none",
    alpha: float = 1.0,
) -> Pipeline:
    """Constructs a scikit-learn Pipeline with:
    - StandardScaler for numerical features (fit strictly on train)
    - OneHotEncoder for categorical features (fit strictly on train)
    - LinearRegression or regularized Ridge model
    """
    transformers = []
    if numeric_features:
        transformers.append(("num", StandardScaler(), numeric_features))
    if categorical_features:
        transformers.append(("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), categorical_features))

    preprocessor = ColumnTransformer(transformers=transformers, remainder="drop")

    if regularization == "ridge":
        regressor = Ridge(alpha=alpha, positive=False)
    else:
        regressor = LinearRegression()

    pipeline = Pipeline(steps=[
        ("preprocessor", preprocessor),
        ("regressor", regressor),
    ])

    X_train = train_df[numeric_features + categorical_features]
    y_train = train_df[target_col].values

    print(f"[TRAIN] Fitting preprocessing pipeline and Linear Regression model on {len(X_train)} training records...")
    pipeline.fit(X_train, y_train)
    print("[TRAIN] Training successfully completed.")

    return pipeline


# ----------------------------------------------------------------------
# 5. Evaluation & Physical Post-Processing
# ----------------------------------------------------------------------
def evaluate_split(
    pipeline: Pipeline,
    df: pd.DataFrame,
    target_col: str,
    feature_cols: list[str],
    capacity_kw: float | None = None,
) -> tuple[np.ndarray, dict[str, float]]:
    """Generates predictions and computes solar-domain evaluation metrics:
    - MAE (Mean Absolute Error)
    - RMSE (Root Mean Squared Error)
    - nRMSE (Normalized RMSE by capacity or max observed power)
    - R² (Coefficient of Determination)
    - Daylight_MAE & Daylight_RMSE (evaluated strictly when actual > 0.01 kW to avoid artificial night deflation)
    """
    X = df[feature_cols]
    y_true = df[target_col].values

    y_pred_raw = pipeline.predict(X)

    # Physical post-processing: rooftop solar output cannot physically be negative
    y_pred = np.clip(y_pred_raw, a_min=0.0, a_max=None)

    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
    r2 = float(r2_score(y_true, y_pred))

    ref_capacity = capacity_kw if capacity_kw else (float(np.max(y_true)) if np.max(y_true) > 0 else 1.0)
    nrmse = float(rmse / ref_capacity)

    # Daylight-only metrics (where actual solar generation is active > 0.01 kW)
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
# 6. Visualizations (Actual vs Pred, Residuals, Feature Relationships, Coefficients)
# ----------------------------------------------------------------------
def generate_visualizations(
    pipeline: Pipeline,
    df: pd.DataFrame,
    y_pred: np.ndarray,
    time_col: str,
    target_col: str,
    numeric_features: list[str],
    categorical_features: list[str],
    output_dir: Path,
    split_name: str,
) -> None:
    """Generates all 4 required plots:
    1. Actual vs Predicted time-series overlay
    2. Residual error distribution and residual vs predicted plot
    3. Feature relationships scatter plot
    4. Model coefficients bar chart
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid", palette="muted")
    y_true = df[target_col].values
    residuals = y_true - y_pred

    # 1. Actual vs Predicted Plot (Zoomed in on 7-10 days for scannability)
    display_rows = min(len(df), 24 * 7)
    plt.figure(figsize=(14, 5))
    plt.plot(df[time_col].iloc[:display_rows], y_true[:display_rows], label="Actual Solar Generation (kW)", color="#1f77b4", linewidth=2.0)
    plt.plot(df[time_col].iloc[:display_rows], y_pred[:display_rows], label="Linear Regression Predicted (kW)", color="#ff7f0e", linestyle="--", linewidth=1.8)
    plt.xlabel("Timestamp", fontsize=11)
    plt.ylabel("Solar Generation (kW)", fontsize=11)
    plt.title(f"SolarSaathi: Actual vs. Linear Regression Predictions ({split_name.title()} Set)", fontsize=13, fontweight="bold")
    plt.legend(frameon=True)
    plt.tight_layout()
    plt.savefig(output_dir / f"{split_name}_actual_vs_predicted.png", dpi=200)
    plt.close()

    # 2. Residual Distribution and Residual vs Predicted
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
    sns.histplot(residuals, kde=True, bins=40, ax=ax1, color="#2ca02c")
    ax1.axvline(0, color="red", linestyle=":", linewidth=1.5, label="Zero Error")
    ax1.set_title(f"Residual Error Distribution ({split_name.title()})", fontsize=12, fontweight="bold")
    ax1.set_xlabel("Residual (Actual - Predicted) [kW]")
    ax1.legend()

    ax2.scatter(y_pred, residuals, alpha=0.4, color="#9467bd", edgecolors="none", s=25)
    ax2.axhline(0, color="red", linestyle=":", linewidth=1.5)
    ax2.set_title("Residuals vs. Predicted Values", fontsize=12, fontweight="bold")
    ax2.set_xlabel("Predicted Generation (kW)")
    ax2.set_ylabel("Residual (kW)")
    plt.tight_layout()
    plt.savefig(output_dir / f"{split_name}_residual_analysis.png", dpi=200)
    plt.close()

    # 3. Feature Relationships with Target
    top_features = numeric_features[: min(3, len(numeric_features))]
    if top_features:
        fig, axes = plt.subplots(1, len(top_features), figsize=(5 * len(top_features), 4))
        if len(top_features) == 1:
            axes = [axes]
        for ax, feat in zip(axes, top_features):
            ax.scatter(df[feat], y_true, alpha=0.3, color="#d62728", s=15)
            ax.set_title(f"{feat} vs {target_col}", fontsize=11, fontweight="bold")
            ax.set_xlabel(feat)
            ax.set_ylabel(target_col)
        plt.tight_layout()
        plt.savefig(output_dir / f"{split_name}_feature_relationships.png", dpi=200)
        plt.close()

    # 4. Model Coefficients Bar Chart (trained weights)
    regressor = pipeline.named_steps["regressor"]
    preprocessor = pipeline.named_steps["preprocessor"]

    feature_names = []
    if numeric_features:
        feature_names.extend(numeric_features)
    if categorical_features:
        cat_encoder = preprocessor.named_transformers_["cat"]
        cat_encoded_names = cat_encoder.get_feature_names_out(categorical_features).tolist()
        feature_names.extend(cat_encoded_names)

    if hasattr(regressor, "coef_") and len(feature_names) == len(regressor.coef_):
        coef_series = pd.Series(regressor.coef_, index=feature_names).sort_values()
        plt.figure(figsize=(10, max(4, len(feature_names) * 0.35)))
        coef_series.plot(kind="barh", color="#17becf")
        plt.axvline(0, color="black", linestyle="--", linewidth=0.8)
        plt.title("Learned Feature Coefficients (Weights)", fontsize=12, fontweight="bold")
        plt.xlabel("Coefficient Value (effect per 1 std-dev)")
        plt.tight_layout()
        plt.savefig(output_dir / "model_coefficients.png", dpi=200)
        plt.close()


# ----------------------------------------------------------------------
# 7. End-to-End Pipeline Execution
# ----------------------------------------------------------------------
def run_linear_regression(
    data_path: str = "data.csv",
    time_col: str | None = None,
    target_col: str | None = None,
    regularization: str = "none",
    alpha: float = 1.0,
    output_dir: str = "regression_output",
) -> None:
    print("=" * 70)
    print(" SolarSaathi - Solar Energy Generation Linear Regression Pipeline")
    print("=" * 70)

    # 1. Load & Inspect
    raw_df, t_col, tgt_col, f_cols = load_and_inspect_dataset(data_path, target_col, time_col)

    # 2. Clean & Preprocess
    cleaned_df, num_cols, cat_cols = clean_and_preprocess_data(raw_df, t_col, tgt_col, f_cols)

    # 3. Chronological Split (Leakage-free)
    train_df, val_df, test_df = chronological_split(cleaned_df)

    # 4. Build and Train Model Pipeline
    pipeline = build_and_train_pipeline(
        train_df=train_df,
        target_col=tgt_col,
        numeric_features=num_cols,
        categorical_features=cat_cols,
        regularization=regularization,
        alpha=alpha,
    )

    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    # 5. Evaluate on Validation and Test Sets
    evaluation_summary = {}

    for split_name, split_df in [("validation", val_df), ("test", test_df)]:
        split_dir = out_path / split_name
        split_dir.mkdir(parents=True, exist_ok=True)

        y_pred, metrics = evaluate_split(
            pipeline=pipeline,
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

        # Visualizations
        generate_visualizations(
            pipeline=pipeline,
            df=split_df,
            y_pred=y_pred,
            time_col=t_col,
            target_col=tgt_col,
            numeric_features=num_cols,
            categorical_features=cat_cols,
            output_dir=split_dir,
            split_name=split_name,
        )

        print(f"\n[METRICS] {split_name.upper()} SET:")
        for k, v in metrics.items():
            print(f"  {k}: {v}")
        print(f"  Saved outputs to: {split_dir}")

    # 6. Save Model & Preprocessing Pipeline Artifact
    model_artifact_path = out_path / "solar_linear_regression_pipeline.joblib"
    metadata = {
        "time_col": t_col,
        "target_col": tgt_col,
        "numeric_features": num_cols,
        "categorical_features": cat_cols,
        "trained_timestamp": datetime.now().isoformat(),
        "metrics": evaluation_summary,
    }
    joblib.dump({"pipeline": pipeline, "metadata": metadata}, model_artifact_path)
    print(f"\n[SAVE] Model & Preprocessing pipeline saved to: {model_artifact_path}")
    print("[SUCCESS] All tasks completed successfully.")


# ----------------------------------------------------------------------
# 8. Reusable Prediction Function for FastAPI Integration
# ----------------------------------------------------------------------
_CACHED_MODEL_BUNDLE = None

def predict_solar_generation(
    input_data: dict | list[dict] | pd.DataFrame,
    model_path: str = "regression_output/solar_linear_regression_pipeline.joblib",
) -> list[float]:
    """Reusable prediction interface for backend / FastAPI integration.

    Parameters:
        input_data: Feature dictionary (single sample), list of dicts, or pandas DataFrame.
        model_path: Path to the saved joblib pipeline bundle.

    Returns:
        List of forecasted solar generation values in kW.
    """
    global _CACHED_MODEL_BUNDLE
    if _CACHED_MODEL_BUNDLE is None:
        if not os.path.exists(model_path):
            raise FileNotFoundError(f"Trained model artifact not found at '{model_path}'. Run training first.")
        _CACHED_MODEL_BUNDLE = joblib.load(model_path)

    pipeline = _CACHED_MODEL_BUNDLE["pipeline"]
    meta = _CACHED_MODEL_BUNDLE["metadata"]
    expected_cols = meta["numeric_features"] + meta["categorical_features"]

    if isinstance(input_data, dict):
        df_input = pd.DataFrame([input_data])
    elif isinstance(input_data, list):
        df_input = pd.DataFrame(input_data)
    elif isinstance(input_data, pd.DataFrame):
        df_input = input_data.copy()
    else:
        raise ValueError("input_data must be a dict, list of dicts, or pandas DataFrame.")

    # Validate presence of required features
    missing_features = [col for col in expected_cols if col not in df_input.columns]
    if missing_features:
        raise ValueError(f"Input data is missing required features: {missing_features}")

    # Predict & apply physical non-negative constraint
    raw_preds = pipeline.predict(df_input[expected_cols])
    clean_preds = np.clip(raw_preds, a_min=0.0, a_max=None)
    return [round(float(p), 4) for p in clean_preds]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SolarSaathi Linear Regression Forecasting Pipeline")
    parser.add_argument("--data", type=str, default="data.csv", help="Path to solar dataset CSV.")
    parser.add_argument("--time-col", type=str, default=None, help="Name of timestamp column.")
    parser.add_argument("--target", type=str, default=None, help="Name of target solar generation column.")
    parser.add_argument("--regularization", type=str, default="none", choices=["none", "ridge"], help="Type of regularization.")
    parser.add_argument("--alpha", type=float, default=1.0, help="Regularization strength for Ridge.")
    parser.add_argument("--output", type=str, default="regression_output", help="Directory to save outputs and artifacts.")
    args = parser.parse_args()

    run_linear_regression(
        data_path=args.data,
        time_col=args.time_col,
        target_col=args.target,
        regularization=args.regularization,
        alpha=args.alpha,
        output_dir=args.output,
    )
