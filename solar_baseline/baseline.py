import os
import json
from pathlib import Path
from datetime import datetime

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score


# ----------------------------------------------------------------------
# 1. Data loading (real or synthetic)
# ----------------------------------------------------------------------
def load_dataset(path: str) -> pd.DataFrame:
    """Load a CSV dataset. If the file does not exist, generate a realistic
    synthetic hourly dataset (60 days) for demonstration purposes.
    """
    if Path(path).exists():
        print(f"[INFO] Loading dataset from: {path}")
        df = pd.read_csv(path)
    else:
        print(f"[INFO] '{path}' not found. Generating synthetic demo dataset (60 days, hourly)...")
        # 60 days of hourly generation with realistic diurnal solar profile
        np.random.seed(42)
        rng = pd.date_range(end=datetime.now().replace(minute=0, second=0, microsecond=0), periods=60 * 24, freq="h")
        hour = rng.hour

        # Base clear-sky curve (peaking at solar noon ~12-13h, strictly 0 at night)
        # Daylight hours roughly 6:00 to 18:00
        daylight = (hour >= 6) & (hour <= 18)
        base = np.zeros(len(rng), dtype=float)
        # Sine wave over 12 hours of daylight: 5.0 kW peak rooftop system
        base[daylight] = np.sin((hour[daylight] - 6) / 12.0 * np.pi) * 5.0

        # Cloud attenuation factor varying smoothly day-to-day and hour-to-hour
        noise = np.random.uniform(0.6, 1.0, size=len(rng))
        generation = np.maximum(0.0, np.round(base * noise, 3))

        df = pd.DataFrame({"timestamp": rng, "generation_kw": generation})
    return df


# ----------------------------------------------------------------------
# 2. Pre-processing & Column Inference
# ----------------------------------------------------------------------
def infer_columns(df: pd.DataFrame) -> tuple[str, str]:
    """Heuristically locate the timestamp column and the solar generation target column."""
    timestamp_col = None
    target_col = None

    for col in df.columns:
        low = col.lower()
        if timestamp_col is None and any(k in low for k in ("time", "date", "datetime")):
            timestamp_col = col
        if target_col is None and any(k in low for k in ("gen", "power", "kw", "output", "solar", "target")):
            target_col = col

    if not timestamp_col or not target_col:
        # Fallback to first datetime/string column and first float column
        for col in df.columns:
            if timestamp_col is None and (pd.api.types.is_datetime64_any_dtype(df[col]) or pd.api.types.is_object_dtype(df[col])):
                timestamp_col = col
            elif target_col is None and pd.api.types.is_numeric_dtype(df[col]):
                target_col = col

    if not timestamp_col or not target_col:
        raise ValueError(
            f"Unable to infer timestamp and target columns from columns: {list(df.columns)}. "
            "Please ensure your dataset contains a datetime column and a numeric generation column."
        )
    return timestamp_col, target_col


def preprocess(df: pd.DataFrame) -> pd.DataFrame:
    """Clean and prepare the dataframe:
    - Identifies timestamp & generation columns
    - Parses timestamps to datetime
    - Sorts chronologically
    - Drops duplicates
    - Imputes missing generation readings appropriately
    - Enforces physical solar constraint (generation >= 0)
    """
    ts_col, tgt_col = infer_columns(df)
    print(f"[INFO] Using timestamp column: '{ts_col}', generation target column: '{tgt_col}'")

    cleaned = df[[ts_col, tgt_col]].copy()
    cleaned = cleaned.rename(columns={ts_col: "timestamp", tgt_col: "generation"})

    cleaned["timestamp"] = pd.to_datetime(cleaned["timestamp"], errors="coerce")
    cleaned = cleaned.dropna(subset=["timestamp"])

    cleaned = cleaned.sort_values("timestamp")
    cleaned = cleaned.drop_duplicates(subset=["timestamp"], keep="last")

    cleaned["generation"] = pd.to_numeric(cleaned["generation"], errors="coerce")
    # Forward fill then backward fill for minor gaps
    cleaned["generation"] = cleaned["generation"].ffill().bfill()
    # Physical solar generation cannot be negative
    cleaned["generation"] = cleaned["generation"].clip(lower=0.0)

    return cleaned.reset_index(drop=True)


# ----------------------------------------------------------------------
# 3. Chronological train/val/test split (zero data leakage)
# ----------------------------------------------------------------------
def split_chronological(
    df: pd.DataFrame, train_frac: float = 0.70, val_frac: float = 0.15
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Chronologically splits the data into train, validation, and test sets."""
    n = len(df)
    train_end = int(n * train_frac)
    val_end = train_end + int(n * val_frac)

    train = df.iloc[:train_end].reset_index(drop=True)
    val = df.iloc[train_end:val_end].reset_index(drop=True)
    test = df.iloc[val_end:].reset_index(drop=True)

    print(f"[INFO] Chronological Split: Train={len(train)}, Val={len(val)}, Test={len(test)}")
    return train, val, test


# ----------------------------------------------------------------------
# 4. Persistence Forecast Strategies
# ----------------------------------------------------------------------
def persistence_forecast(
    df: pd.DataFrame,
    horizon: int = 24,
    mode: str = "diurnal",
    season_period: int = 24,
) -> pd.Series:
    """Persistence forecasting for solar energy.

    Parameters
    ----------
    df : pd.DataFrame
        Must contain 'generation' column.
    horizon : int
        Steps ahead to forecast.
    mode : str
        - 'diurnal' (recommended for solar when horizon is multiple of 24h, or daily cyclic):
          Forecast uses the observation from the same time in the previous cycle: shift(season_period).
        - 'naive':
          Forecast uses the most recent observation: shift(horizon).
    season_period : int
        The period of diurnal seasonality (e.g. 24 for hourly data).
    """
    if mode == "diurnal":
        # Uses generation from the same time yesterday (t - 24), accounting for night/day cycle
        return df["generation"].shift(season_period)
    else:
        # Standard naive persistence: y(t+h) = y(t)
        return df["generation"].shift(horizon)


# ----------------------------------------------------------------------
# 5. Evaluation Metrics
# ----------------------------------------------------------------------
def evaluate(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    """Calculate MAE, RMSE, R2, and daylight-only metrics."""
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
    r2 = float(r2_score(y_true, y_pred))

    # Also compute daylight-only MAE (where actual > 0) to avoid artificially deflating MAE with night zeros
    daylight_mask = y_true > 0.01
    daylight_mae = float(mean_absolute_error(y_true[daylight_mask], y_pred[daylight_mask])) if np.any(daylight_mask) else 0.0

    return {
        "MAE": round(mae, 4),
        "RMSE": round(rmse, 4),
        "R2": round(r2, 4),
        "Daylight_MAE": round(daylight_mae, 4),
    }


# ----------------------------------------------------------------------
# 6. Plotting Utilities
# ----------------------------------------------------------------------
def plot_results(
    df: pd.DataFrame,
    preds: pd.Series,
    horizon: int,
    out_dir: str,
    split_name: str,
) -> None:
    os.makedirs(out_dir, exist_ok=True)
    sns.set_theme(style="whitegrid")

    # Limit plotting to first 7-10 days of the split for visual clarity
    plot_slice = df.iloc[: min(len(df), 24 * 7)]
    pred_slice = preds.iloc[: len(plot_slice)]

    # Actual vs Prediction Plot
    plt.figure(figsize=(14, 5))
    plt.plot(plot_slice["timestamp"], plot_slice["generation"], label="Actual Generation", color="#1f77b4", linewidth=1.8)
    plt.plot(plot_slice["timestamp"], pred_slice, label=f"Persistence (h={horizon})", color="#ff7f0e", linestyle="--", linewidth=1.6)
    plt.xlabel("Timestamp", fontsize=11)
    plt.ylabel("Generation (kW)", fontsize=11)
    plt.title(f"SolarSaathi: Actual vs. Persistence Baseline ({split_name.title()} Set)", fontsize=13, fontweight="bold")
    plt.legend(frameon=True)
    plt.tight_layout()
    plt.savefig(os.path.join(out_dir, f"{split_name}_actual_vs_pred.png"), dpi=200)
    plt.close()

    # Residuals Distribution Plot
    residuals = (df["generation"] - preds).dropna()
    plt.figure(figsize=(10, 4))
    sns.histplot(residuals, kde=True, bins=40, color="#2ca02c")
    plt.axvline(0, color="red", linestyle=":", linewidth=1.5, label="Zero Error")
    plt.title(f"Residual Error Distribution ({split_name.title()} Set)", fontsize=12, fontweight="bold")
    plt.xlabel("Residual Error (Actual - Predicted) [kW]", fontsize=11)
    plt.ylabel("Frequency", fontsize=11)
    plt.legend()
    plt.tight_layout()
    plt.savefig(os.path.join(out_dir, f"{split_name}_residuals.png"), dpi=200)
    plt.close()


# ----------------------------------------------------------------------
# 7. End-to-End Pipeline
# ----------------------------------------------------------------------
def run_baseline(
    dataset_path: str = "data.csv",
    horizon: int = 24,
    mode: str = "diurnal",
    output_dir: str = "baseline_output",
) -> None:
    print("=" * 60)
    print(" SolarSaathi - Solar Energy Generation Persistence Baseline")
    print("=" * 60)

    raw_df = load_dataset(dataset_path)
    clean_df = preprocess(raw_df)
    train, val, test = split_chronological(clean_df)

    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    for split_name, split_df in [("validation", val), ("test", test)]:
        preds = persistence_forecast(split_df, horizon=horizon, mode=mode)

        valid_mask = preds.notna()
        metrics = evaluate(split_df.loc[valid_mask, "generation"].values, preds[valid_mask].values)

        split_dir = out_path / split_name
        split_dir.mkdir(parents=True, exist_ok=True)

        # Save predictions CSV
        pred_df = pd.DataFrame({
            "timestamp": split_df["timestamp"],
            "actual_kw": split_df["generation"],
            "predicted_kw": preds,
        })
        pred_df.to_csv(split_dir / "predictions.csv", index=False)

        # Save metrics JSON
        with open(split_dir / "metrics.json", "w") as f:
            json.dump(metrics, f, indent=2)

        # Plots
        plot_results(split_df, preds, horizon, str(split_dir), split_name)

        print(f"\n[METRICS] {split_name.upper()} SET (Horizon={horizon}, Mode='{mode}'):")
        for k, v in metrics.items():
            print(f"  {k}: {v}")
        print(f"  Outputs saved in: {split_dir}")

    print("\n[SUCCESS] Baseline evaluation completed.")


# ----------------------------------------------------------------------
# 8. Reusable Prediction Function for FastAPI Integration
# ----------------------------------------------------------------------
def predict_next(
    recent_readings: list[float] | pd.Series,
    horizon: int = 24,
    mode: str = "diurnal",
    season_period: int = 24,
) -> float:
    """Reusable prediction function for integration with FastAPI / Android backend.

    Parameters
    ----------
    recent_readings : list[float] or pd.Series
        Recent historical solar generation values chronologically ordered (latest is last).
    horizon : int
        Forecast horizon steps ahead.
    mode : str
        'diurnal' (same time yesterday) or 'naive' (last observed reading).
    season_period : int
        Number of steps in 1 diurnal cycle (e.g., 24 for 1-hour steps).

    Returns
    -------
    float
        Predicted solar power generation in kW.
    """
    if isinstance(recent_readings, list):
        readings = pd.Series(recent_readings)
    else:
        readings = recent_readings

    if len(readings) == 0:
        raise ValueError("Cannot forecast from an empty readings list.")

    if mode == "diurnal" and len(readings) >= season_period:
        # Value from exactly 1 solar cycle (24h) prior
        predicted_val = float(readings.iloc[-season_period])
    else:
        # Fallback to naive persistence: most recent observation
        predicted_val = float(readings.iloc[-1])

    return max(0.0, predicted_val)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="SolarSaathi Persistence Baseline Model")
    parser.add_argument("--data", type=str, default="data.csv", help="Path to input CSV dataset.")
    parser.add_argument("--horizon", type=int, default=24, help="Forecast horizon (number of time steps).")
    parser.add_argument(
        "--mode",
        type=str,
        default="diurnal",
        choices=["diurnal", "naive"],
        help="Persistence mode: 'diurnal' (same time yesterday) or 'naive' (last value).",
    )
    parser.add_argument("--output", type=str, default="baseline_output", help="Output directory for predictions and plots.")
    args = parser.parse_args()

    run_baseline(args.data, args.horizon, args.mode, args.output)
