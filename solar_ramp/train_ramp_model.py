#!/usr/bin/env python3
"""SolarSaathi - Supervised Ramp Prediction Model for Solar Power Generation
=============================================================================
This module trains and evaluates a machine learning model to predict significant
future upward or downward changes (ramps) in solar power generation over a
configurable forecast horizon H.

Key Objectives:
- Predict sudden generation drops (Down-Ramps) caused by rapid cloud occlusion,
  thunderstorms, or extreme weather fronts to alert operators and home batteries.
- Strictly prevent lookahead leakage: future generation is used ONLY to compute
  training labels, NEVER as input features.
- Handle class imbalance using cost-sensitive XGBoost and precision-recall threshold tuning.
- Evaluate using Precision, Recall, F1, PR-AUC, and False Alarm Rate (FAR).

Important Engineering Nuance:
A predicted solar ramp represents an impending statistical/meteorological drop in
solar fuel (sunlight). It is NOT a confirmed hardware or inverter failure.

Author: SolarSaathi Senior ML Engineering Team
"""

import argparse
import json
import os
import sys
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Tuple, Union

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier


# =====================================================================
# 1. HIGH-FIDELITY BENCHMARK DATASET GENERATOR
# =====================================================================

def generate_benchmark_ramp_dataset(days: int = 120, rated_capacity_kw: float = 5.0) -> pd.DataFrame:
    """Generates realistic rooftop solar telemetry with natural weather-induced ramps:
    - Diurnal solar irradiance cycles.
    - Passing cumulus and storm cloud fronts causing sharp drops (>20% capacity in 1 hour).
    - Rapid post-cloud recovery up-ramps.
    """
    np.random.seed(42)
    start_date = pd.Timestamp("2026-07-01 00:00:00")
    total_hours = days * 24
    timestamps = pd.date_range(start=start_date, periods=total_hours, freq="h")

    hour = timestamps.hour.values
    day_idx = np.arange(total_hours) // 24

    # Solar elevation angle
    solar_elev = np.maximum(0.0, np.sin(np.pi * (hour - 6) / 12.0))
    solar_elev[hour < 6] = 0.0
    solar_elev[hour > 18] = 0.0

    clear_sky_ghi = solar_elev * 980.0

    # Simulating weather regimes and stochastic cloud events
    # Cloud attenuation factor: 1.0 = clear sky, 0.2 = heavy storm cloud
    cloud_factor = np.ones(total_hours, dtype=np.float64)
    cloud_cover = np.zeros(total_hours, dtype=np.float64)

    # Inject intermittent cloud events (duration 1-4 hours) during daytime
    i = 0
    while i < total_hours:
        if 8 <= hour[i] <= 16 and np.random.rand() < 0.12:
            # Cloud front arrives
            cloud_dur = np.random.randint(1, 4)
            severity = np.random.uniform(0.15, 0.45)  # 55% to 85% light blockage
            for d in range(cloud_dur):
                if i + d < total_hours:
                    cloud_factor[i + d] = severity
                    cloud_cover[i + d] = np.random.uniform(70.0, 95.0)
            i += cloud_dur
        else:
            cloud_factor[i] = np.random.uniform(0.90, 1.0)
            cloud_cover[i] = np.random.uniform(5.0, 25.0)
            i += 1

    actual_ghi = np.maximum(0.0, clear_sky_ghi * cloud_factor)
    dni = np.maximum(0.0, actual_ghi * 0.75 * solar_elev)
    dhi = np.maximum(0.0, actual_ghi - dni * solar_elev)

    amb_temp = 20.0 + 12.0 * np.sin(np.pi * (hour - 9) / 12.0) + np.random.normal(0, 1.2, total_hours)
    mod_temp = amb_temp + (actual_ghi / 800.0) * 26.0
    humidity = np.clip(60.0 - 25.0 * np.sin(np.pi * (hour - 6) / 12.0) + (cloud_cover / 3.0), 10.0, 95.0)

    # PV system conversion
    temp_loss = 1.0 - 0.004 * np.maximum(0.0, mod_temp - 25.0)
    ideal_power = (actual_ghi / 1000.0) * rated_capacity_kw * temp_loss
    actual_power = np.maximum(0.0, ideal_power + np.random.normal(0, 0.03, total_hours))
    actual_power[actual_ghi < 10.0] = 0.0

    df = pd.DataFrame({
        "timestamp": timestamps,
        "generation_kw": np.round(actual_power, 4),
        "ghi_w_m2": np.round(actual_ghi, 2),
        "dni_w_m2": np.round(dni, 2),
        "dhi_w_m2": np.round(dhi, 2),
        "ambient_temp_c": np.round(amb_temp, 2),
        "module_temp_c": np.round(mod_temp, 2),
        "relative_humidity_pct": np.round(humidity, 2),
        "cloud_cover_pct": np.round(cloud_cover, 2),
    })

    return df


# =====================================================================
# 2. RAMP LABEL GENERATION & VERIFICATION
# =====================================================================

def construct_ramp_labels(
    df: pd.DataFrame,
    target_col: str,
    forecast_horizon: int = 1,
    rated_capacity_kw: float = 5.0,
    ramp_threshold_ratio: float = 0.20,
) -> pd.DataFrame:
    """Constructs future generation ramp labels without data leakage.

    Definition:
    - Delta P = P_{t+H} - P_t
    - Capacity Normalized Ramp Rate = Delta P / P_capacity
    - Threshold = ramp_threshold_ratio * P_capacity (e.g. 0.20 * 5.0 kW = 1.0 kW change in 1 hour)
    - Down-Ramp (label=1): Delta P <= -threshold (rapid drop in generation)
    - Stable / No-Ramp (label=0): Delta P > -threshold

    IMPORTANT:
    Future values (P_{t+H}) are used ONLY to construct the ground-truth target vector y.
    P_{t+H} is strictly DROPPED before feeding features into the predictor.
    """
    df = df.copy()
    abs_threshold_kw = ramp_threshold_ratio * rated_capacity_kw

    # Compute future generation change over horizon H
    future_gen = df[target_col].shift(-forecast_horizon)
    current_gen = df[target_col]
    delta_p = future_gen - current_gen
    capacity_ramp_pct = (delta_p / rated_capacity_kw) * 100.0

    # Binary Down-Ramp Label (Primary Alert Focus)
    # Only meaningful during daylight hours where initial generation is non-trivial (>0.2 kW)
    is_daylight_now = current_gen > 0.2
    is_down_ramp = (delta_p <= -abs_threshold_kw) & is_daylight_now
    is_up_ramp = (delta_p >= abs_threshold_kw) & (future_gen > 0.2)

    df["future_generation_kw"] = future_gen
    df["delta_p_kw"] = delta_p
    df["ramp_rate_pct"] = capacity_ramp_pct
    df["is_down_ramp"] = is_down_ramp.astype(int)
    df["is_up_ramp"] = is_up_ramp.astype(int)

    # 3-Class Categorical Label: -1 (Down-Ramp), 0 (Stable), 1 (Up-Ramp)
    df["ramp_class"] = 0
    df.loc[is_down_ramp, "ramp_class"] = -1
    df.loc[is_up_ramp, "ramp_class"] = 1

    return df


# =====================================================================
# 3. FEATURE ENGINEERING (STRICTLY CAUSAL / NO LOOKAHEAD)
# =====================================================================

def engineer_ramp_features(
    df: pd.DataFrame,
    time_col: str,
    target_col: str,
    rated_capacity_kw: float = 5.0,
) -> Tuple[pd.DataFrame, List[str]]:
    """Engineers physical and time-series features using ONLY data available at time t.

    Features Created:
    - Lagged generation: P_t, P_{t-1}, P_{t-2}
    - Recent rate of change: Delta P_{t-1 -> t} = P_t - P_{t-1}
    - Rolling window statistics: Mean and standard deviation (volatility) of generation over 3 hours
    - Current irradiance: GHI_t, DNI_t, DHI_t, Delta GHI_{t-1 -> t}
    - Clear-sky baseline proxy: P_clearsky,t and Clear-sky index k_t = P_t / (P_clearsky + eps)
    - Diffuse fraction: DHI_t / (GHI_t + eps)
    - Weather indicators: Temp, Module Temp, Relative Humidity, Cloud Cover, and Cloud Cover change rate
    - Cyclic solar time: sin(hour), cos(hour)
    """
    df = df.copy()
    features: List[str] = []

    # 1. Target generation lags and differences
    df["gen_lag1"] = df[target_col].shift(1)
    df["gen_lag2"] = df[target_col].shift(2)
    df["gen_diff1"] = df[target_col] - df["gen_lag1"]
    df["gen_diff2"] = df["gen_lag1"] - df["gen_lag2"]
    features.extend([target_col, "gen_lag1", "gen_lag2", "gen_diff1", "gen_diff2"])

    # 2. Rolling volatility / stability (past 3 hours)
    df["gen_rolling_mean_3h"] = df[target_col].rolling(window=3, min_periods=1).mean()
    df["gen_rolling_std_3h"] = df[target_col].rolling(window=3, min_periods=1).std().fillna(0.0)
    features.extend(["gen_rolling_mean_3h", "gen_rolling_std_3h"])

    # 3. Irradiance features and rate of change
    if "ghi_w_m2" in df.columns:
        df["ghi_diff1"] = df["ghi_w_m2"] - df["ghi_w_m2"].shift(1)
        features.extend(["ghi_w_m2", "ghi_diff1"])

        # Diffuse fraction (high diffuse fraction indicates cloud presence)
        if "dhi_w_m2" in df.columns:
            df["diffuse_fraction"] = np.clip(df["dhi_w_m2"] / np.maximum(df["ghi_w_m2"], 10.0), 0.0, 1.0)
            features.extend(["dhi_w_m2", "diffuse_fraction"])

        if "dni_w_m2" in df.columns:
            features.append("dni_w_m2")

    # 4. Clear-Sky Index and Performance Ratio Proxy
    if "ghi_w_m2" in df.columns:
        exp_power = (df["ghi_w_m2"] / 1000.0) * rated_capacity_kw
        df["clear_sky_index"] = np.clip(df[target_col] / np.maximum(exp_power, 0.1), 0.0, 2.0)
        features.append("clear_sky_index")

    # 5. Meteorological covariates
    for col in ["ambient_temp_c", "module_temp_c", "relative_humidity_pct", "cloud_cover_pct"]:
        if col in df.columns:
            features.append(col)

    if "cloud_cover_pct" in df.columns:
        df["cloud_cover_diff1"] = df["cloud_cover_pct"] - df["cloud_cover_pct"].shift(1)
        features.append("cloud_cover_diff1")

    # 6. Cyclic time features
    hour = df[time_col].dt.hour
    df["sin_hour"] = np.sin(2 * np.pi * hour / 24.0)
    df["cos_hour"] = np.cos(2 * np.pi * hour / 24.0)
    features.extend(["sin_hour", "cos_hour"])

    # Daylight indicator (helps model focus on daytime power shifts)
    df["is_daylight"] = ((hour >= 6) & (hour <= 18)).astype(float)
    features.append("is_daylight")

    # Clean NaNs caused by lagging/differencing
    df = df.bfill().ffill()

    return df, features


# =====================================================================
# 4. CHRONOLOGICAL SPLITTING & DATASET PREPARATION
# =====================================================================

def split_chronological_ramp_data(
    df: pd.DataFrame,
    features: List[str],
    label_col: str = "is_down_ramp",
    forecast_horizon: int = 1,
    train_ratio: float = 0.70,
    val_ratio: float = 0.15,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, pd.DataFrame]:
    """Chronologically splits dataset into Train (70%), Validation (15%), and Test (15%).

    The last H samples of the entire series are trimmed because their future target
    cannot be known without lookahead beyond the dataset boundary.
    """
    # Drop the trailing H samples whose future labels cannot be evaluated
    valid_df = df.iloc[:-forecast_horizon].copy().reset_index(drop=True)
    n = len(valid_df)

    n_train = int(n * train_ratio)
    n_val = int(n * val_ratio)

    train_df = valid_df.iloc[:n_train]
    val_df = valid_df.iloc[n_train:n_train + n_val]
    test_df = valid_df.iloc[n_train + n_val:]

    X_train = train_df[features].values
    y_train = train_df[label_col].values

    X_val = val_df[features].values
    y_val = val_df[label_col].values

    X_test = test_df[features].values
    y_test = test_df[label_col].values

    print(f"[SPLIT] Chronological Split: Train={len(train_df)}, Val={len(val_df)}, Test={len(test_df)}")
    print(f"[SPLIT] Train Down-Ramps: {np.sum(y_train)} / {len(y_train)} ({np.mean(y_train)*100:.2f}%)")
    print(f"[SPLIT] Val   Down-Ramps: {np.sum(y_val)} / {len(y_val)} ({np.mean(y_val)*100:.2f}%)")
    print(f"[SPLIT] Test  Down-Ramps: {np.sum(y_test)} / {len(y_test)} ({np.mean(y_test)*100:.2f}%)")

    return X_train, y_train, X_val, y_val, X_test, y_test, test_df


# =====================================================================
# 5. MODEL TRAINING & THRESHOLD OPTIMIZATION
# =====================================================================

def train_ramp_classifier(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray,
) -> Tuple[XGBClassifier, StandardScaler, float]:
    """Trains an XGBoost classifier with cost-sensitive weighting and tunes the
    decision threshold on the validation Precision-Recall curve to maximize F1.
    """
    # Feature scaling
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_val_scaled = scaler.transform(X_val)

    # Class imbalance handling via scale_pos_weight
    n_neg = int(np.sum(y_train == 0))
    n_pos = int(np.sum(y_train == 1))
    scale_pos = float(n_neg / max(n_pos, 1))
    print(f"[TRAIN] Class balance: {n_neg} Negative, {n_pos} Positive (scale_pos_weight={scale_pos:.2f})")

    model = XGBClassifier(
        n_estimators=150,
        max_depth=4,
        learning_rate=0.05,
        subsample=0.85,
        colsample_bytree=0.85,
        scale_pos_weight=scale_pos,
        random_state=42,
        eval_metric="logloss",
    )

    model.fit(
        X_train_scaled,
        y_train,
        eval_set=[(X_val_scaled, y_val)],
        verbose=False,
    )

    # Threshold Optimization on Validation Set PR Curve
    val_probs = model.predict_proba(X_val_scaled)[:, 1]
    precisions, recalls, thresholds = precision_recall_curve(y_val, val_probs)

    # Compute F1 scores across thresholds
    f1_scores = 2 * (precisions * recalls) / np.maximum(precisions + recalls, 1e-6)
    best_idx = int(np.argmax(f1_scores))
    best_threshold = float(thresholds[best_idx]) if best_idx < len(thresholds) else 0.50

    print(f"[TUNING] Optimal Decision Threshold on Validation Set: {best_threshold:.4f} (Max Val F1: {f1_scores[best_idx]:.4f})")

    return model, scaler, best_threshold


# =====================================================================
# 6. COMPREHENSIVE EVALUATION METRICS
# =====================================================================

@dataclass
class RampEvaluationMetrics:
    accuracy: float
    precision: float
    recall: float
    f1_score: float
    pr_auc: float
    roc_auc: float
    false_alarm_rate: float
    true_positives: int
    false_positives: int
    true_negatives: int
    false_negatives: int
    total_samples: int
    optimal_threshold: float
    warning_lead_time_hours: int


def evaluate_ramp_model(
    model: XGBClassifier,
    scaler: StandardScaler,
    X_test: np.ndarray,
    y_test: np.ndarray,
    threshold: float,
    lead_time_hours: int = 1,
) -> Tuple[RampEvaluationMetrics, np.ndarray, np.ndarray]:
    """Evaluates the model on unseen test data using optimal threshold."""
    X_test_scaled = scaler.transform(X_test)
    test_probs = model.predict_proba(X_test_scaled)[:, 1]
    test_preds = (test_probs >= threshold).astype(int)

    cm = confusion_matrix(y_test, test_preds)
    tn, fp, fn, tp = cm.ravel()

    # False Alarm Rate (FAR) = FP / (FP + TN)
    far = float(fp / max(fp + tn, 1))

    metrics = RampEvaluationMetrics(
        accuracy=round(float(np.mean(test_preds == y_test)), 4),
        precision=round(float(precision_score(y_test, test_preds, zero_division=0)), 4),
        recall=round(float(recall_score(y_test, test_preds, zero_division=0)), 4),
        f1_score=round(float(f1_score(y_test, test_preds, zero_division=0)), 4),
        pr_auc=round(float(average_precision_score(y_test, test_probs)), 4),
        roc_auc=round(float(roc_auc_score(y_test, test_probs)), 4),
        false_alarm_rate=round(far, 4),
        true_positives=int(tp),
        false_positives=int(fp),
        true_negatives=int(tn),
        false_negatives=int(fn),
        total_samples=len(y_test),
        optimal_threshold=round(float(threshold), 4),
        warning_lead_time_hours=lead_time_hours,
    )

    return metrics, test_probs, test_preds


# =====================================================================
# 7. VISUALIZATION ENGINE
# =====================================================================

def generate_ramp_visualizations(
    test_df: pd.DataFrame,
    time_col: str,
    target_col: str,
    y_test: np.ndarray,
    test_probs: np.ndarray,
    test_preds: np.ndarray,
    feature_names: List[str],
    model: XGBClassifier,
    metrics: RampEvaluationMetrics,
    output_dir: str,
):
    """Generates 4 publication-quality engineering plots:
    1. ramp_timeline.png: Time series of actual generation with True/False Positives and Negatives.
    2. ramp_pr_curve.png: Precision-Recall Curve showing trade-off and chosen threshold.
    3. ramp_confusion_matrix.png: Normalized confusion matrix heatmap.
    4. ramp_feature_importance.png: Top predictive features driving ramp predictions.
    """
    os.makedirs(output_dir, exist_ok=True)
    sns.set_theme(style="whitegrid")

    # -------------------------------------------------------------
    # Plot 1: Timeline of Actual Generation and Ramp Alerts
    # -------------------------------------------------------------
    # Select a 14-day window for clear visual inspection
    window_len = min(336, len(test_df))
    sub_df = test_df.iloc[:window_len].copy()
    sub_y = y_test[:window_len]
    sub_pred = test_preds[:window_len]
    ts = pd.to_datetime(sub_df[time_col])

    fig, ax = plt.subplots(figsize=(15, 6))
    ax.plot(ts, sub_df[target_col], label="Actual Solar Generation (kW)", color="#2563eb", lw=1.8, alpha=0.9)

    # Mark True Positives (Correctly alerted down-ramp)
    tp_mask = (sub_y == 1) & (sub_pred == 1)
    if np.any(tp_mask):
        ax.scatter(ts[tp_mask], sub_df[target_col][tp_mask], color="#16a34a", s=65, zorder=5, label="True Positive (Alert Sent & Ramp Occurred)")

    # Mark False Positives (False Alarm)
    fp_mask = (sub_y == 0) & (sub_pred == 1)
    if np.any(fp_mask):
        ax.scatter(ts[fp_mask], sub_df[target_col][fp_mask], color="#dc2626", s=65, marker="^", zorder=5, label="False Positive (False Alarm)")

    # Mark False Negatives (Missed Ramp)
    fn_mask = (sub_y == 1) & (sub_pred == 0)
    if np.any(fn_mask):
        ax.scatter(ts[fn_mask], sub_df[target_col][fn_mask], color="#d97706", s=65, marker="x", zorder=5, label="False Negative (Missed Down-Ramp)")

    ax.set_title(f"SolarSaathi - Down-Ramp Prediction Timeline ({metrics.warning_lead_time_hours}h Ahead Warning)", fontsize=13, fontweight="bold")
    ax.set_ylabel("Generation (kW)", fontsize=11, fontweight="bold")
    ax.set_xlabel("Timestamp", fontsize=11, fontweight="bold")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d %H:%M"))
    ax.legend(loc="upper right", frameon=True)
    plt.tight_layout()
    p1 = os.path.join(output_dir, "ramp_timeline.png")
    fig.savefig(p1, dpi=200)
    plt.close(fig)
    print(f"[PLOT] Saved ramp timeline plot to: {p1}")

    # -------------------------------------------------------------
    # Plot 2: Precision-Recall Curve
    # -------------------------------------------------------------
    precisions, recalls, thresholds = precision_recall_curve(y_test, test_probs)
    fig, ax = plt.subplots(figsize=(8, 6))
    ax.plot(recalls, precisions, color="#7c3aed", lw=2.2, label=f"PR Curve (PR-AUC = {metrics.pr_auc:.3f})")
    ax.scatter([metrics.recall], [metrics.precision], color="#dc2626", s=90, zorder=5,
               label=f"Selected Threshold = {metrics.optimal_threshold:.2f}\n(P={metrics.precision:.2f}, R={metrics.recall:.2f}, F1={metrics.f1_score:.2f})")
    ax.axhline(np.mean(y_test), color="#9ca3af", linestyle="--", label=f"No-Skill Baseline ({np.mean(y_test)*100:.1f}%)")
    ax.set_title("Precision-Recall Curve for Solar Down-Ramp Prediction", fontsize=12, fontweight="bold")
    ax.set_xlabel("Recall (Sensitivity to Drops)", fontsize=10, fontweight="bold")
    ax.set_ylabel("Precision (Positive Predictive Value)", fontsize=10, fontweight="bold")
    ax.set_ylim([0.0, 1.05])
    ax.set_xlim([0.0, 1.05])
    ax.legend(loc="lower left", frameon=True)
    plt.tight_layout()
    p2 = os.path.join(output_dir, "ramp_pr_curve.png")
    fig.savefig(p2, dpi=200)
    plt.close(fig)
    print(f"[PLOT] Saved Precision-Recall curve to: {p2}")

    # -------------------------------------------------------------
    # Plot 3: Confusion Matrix Heatmap
    # -------------------------------------------------------------
    cm = confusion_matrix(y_test, test_preds)
    cm_norm = cm.astype(float) / cm.sum(axis=1)[:, np.newaxis]

    fig, ax = plt.subplots(figsize=(7, 6))
    annot = np.array([
        [f"{cm[0,0]}\n({cm_norm[0,0]*100:.1f}%)", f"{cm[0,1]}\n({cm_norm[0,1]*100:.1f}%)"],
        [f"{cm[1,0]}\n({cm_norm[1,0]*100:.1f}%)", f"{cm[1,1]}\n({cm_norm[1,1]*100:.1f}%)"]
    ])
    sns.heatmap(cm, annot=annot, fmt="", cmap="Blues", cbar=False, ax=ax,
                xticklabels=["Stable / No-Ramp", "Down-Ramp Alert"],
                yticklabels=["Actual Stable", "Actual Down-Ramp"])
    ax.set_title(f"Confusion Matrix (Test Set, N={len(y_test)})", fontsize=12, fontweight="bold")
    ax.set_ylabel("True Condition", fontsize=10, fontweight="bold")
    ax.set_xlabel("Predicted Condition", fontsize=10, fontweight="bold")
    plt.tight_layout()
    p3 = os.path.join(output_dir, "ramp_confusion_matrix.png")
    fig.savefig(p3, dpi=200)
    plt.close(fig)
    print(f"[PLOT] Saved Confusion Matrix heatmap to: {p3}")

    # -------------------------------------------------------------
    # Plot 4: Top Predictive Features Driving Ramp Forecasts
    # -------------------------------------------------------------
    importances = model.feature_importances_
    sorted_idx = np.argsort(importances)[::-1][:12]
    top_feats = [feature_names[i] for i in sorted_idx]
    top_scores = importances[sorted_idx]

    fig, ax = plt.subplots(figsize=(10, 6))
    ax.barh(range(len(top_feats)), top_scores[::-1], color="#0ea5e9", edgecolor="#0284c7")
    ax.set_yticks(range(len(top_feats)))
    ax.set_yticklabels(top_feats[::-1], fontsize=10, fontweight="bold")
    ax.set_title("Top 12 Predictive Features for Solar Down-Ramp Forecasting", fontsize=12, fontweight="bold")
    ax.set_xlabel("XGBoost Relative Feature Importance (Gain)", fontsize=10, fontweight="bold")
    plt.tight_layout()
    p4 = os.path.join(output_dir, "ramp_feature_importance.png")
    fig.savefig(p4, dpi=200)
    plt.close(fig)
    print(f"[PLOT] Saved Feature Importance bar chart to: {p4}")


# =====================================================================
# 8. REUSABLE INFERENCE FUNCTION FOR BACKEND INTEGRATION
# =====================================================================

def predict_solar_ramp(
    telemetry: Union[Dict[str, Any], List[Dict[str, Any]], pd.DataFrame],
    model_path: str = "ramp_output/solar_ramp_model.joblib",
) -> List[Dict[str, Any]]:
    """Reusable API function predicting impending solar ramps from real-time telemetry.

    Args:
        telemetry: A dictionary, list of dictionaries, or pandas DataFrame of current observations.
        model_path: Path to serialized ramp model bundle.

    Returns:
        List of prediction dictionaries containing ramp probability, alert flag, and interpretation.
    """
    if not os.path.exists(model_path):
        raise FileNotFoundError(f"Trained ramp model bundle not found at: '{model_path}'")

    bundle = joblib.load(model_path)
    model: XGBClassifier = bundle["model"]
    scaler: StandardScaler = bundle["scaler"]
    feature_names: List[str] = bundle["feature_names"]
    threshold: float = bundle["optimal_threshold"]
    rated_capacity_kw: float = bundle["rated_capacity_kw"]
    horizon_hours: int = bundle["forecast_horizon_hours"]

    # Convert input to DataFrame
    if isinstance(telemetry, dict):
        df_in = pd.DataFrame([telemetry])
    elif isinstance(telemetry, list):
        df_in = pd.DataFrame(telemetry)
    elif isinstance(telemetry, pd.DataFrame):
        df_in = telemetry.copy()
    else:
        raise ValueError("telemetry must be a dict, list of dicts, or pandas DataFrame.")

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
    for prob, alert, row in zip(probs, alerts, df_in.to_dict(orient="records")):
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


# =====================================================================
# 9. COMPLETE TRAINING & EVALUATION PIPELINE
# =====================================================================

def run_ramp_pipeline(
    data_path: Optional[str] = None,
    time_col: Optional[str] = None,
    target_col: Optional[str] = None,
    forecast_horizon: int = 1,
    rated_capacity_kw: float = 5.0,
    ramp_threshold_ratio: float = 0.20,
    output_dir: str = "ramp_output",
) -> Dict[str, Any]:
    """Orchestrates end-to-end Ramp Prediction training, tuning, and evaluation."""
    print("=" * 75)
    print(" SolarSaathi - Supervised Solar Ramp Prediction Model Pipeline")
    print("=" * 75)

    # 1. Dataset Ingestion / Synthesis
    if data_path and os.path.exists(data_path):
        print(f"[DATA] Loading dataset from: '{data_path}'...")
        df = pd.read_csv(data_path)
    else:
        print("[DATA] Generating 120-day benchmark rooftop dataset with realistic ramp events...")
        df = generate_benchmark_ramp_dataset(days=120, rated_capacity_kw=rated_capacity_kw)

    # Resolve timestamp & target column names
    if time_col is None or time_col not in df.columns:
        time_col = next((c for c in ["timestamp", "datetime", "date", "time"] if c in df.columns), df.columns[0])
    if target_col is None or target_col not in df.columns:
        target_col = next((c for c in ["generation_kw", "solar_generation", "power_kw"] if c in df.columns), df.select_dtypes(include=[np.number]).columns[-1])

    df[time_col] = pd.to_datetime(df[time_col], errors="coerce")
    df = df.dropna(subset=[time_col, target_col]).sort_values(by=time_col).reset_index(drop=True)
    df = df.drop_duplicates(subset=[time_col]).reset_index(drop=True)

    print(f"[DATA] Timestamp Column: '{time_col}', Target Column: '{target_col}', Samples: {len(df)}")

    # 2. Construct Ramp Labels (Future horizon H)
    print(f"[RAMP] Configuring Horizon: H={forecast_horizon} hour(s), Capacity: {rated_capacity_kw} kW")
    print(f"[RAMP] Threshold: {ramp_threshold_ratio*100:.1f}% capacity ({ramp_threshold_ratio*rated_capacity_kw:.2f} kW change)")
    df = construct_ramp_labels(
        df=df,
        target_col=target_col,
        forecast_horizon=forecast_horizon,
        rated_capacity_kw=rated_capacity_kw,
        ramp_threshold_ratio=ramp_threshold_ratio,
    )

    # 3. Engineer Strictly Causal Features (No future data)
    df, features = engineer_ramp_features(
        df=df,
        time_col=time_col,
        target_col=target_col,
        rated_capacity_kw=rated_capacity_kw,
    )
    print(f"[FEAT] Engineered {len(features)} predictive features: {features[:6]}... (all strictly causal)")

    # 4. Chronological Train, Validation, Test Split
    X_train, y_train, X_val, y_val, X_test, y_test, test_df = split_chronological_ramp_data(
        df=df,
        features=features,
        label_col="is_down_ramp",
        forecast_horizon=forecast_horizon,
    )

    # 5. Model Training & Validation Threshold Tuning
    model, scaler, best_threshold = train_ramp_classifier(X_train, y_train, X_val, y_val)

    # 6. Evaluation on Unseen Test Split
    metrics, test_probs, test_preds = evaluate_ramp_model(
        model=model,
        scaler=scaler,
        X_test=X_test,
        y_test=y_test,
        threshold=best_threshold,
        lead_time_hours=forecast_horizon,
    )

    print("\n" + "=" * 75)
    print(" RAMP PREDICTION MODEL EVALUATION REPORT (TEST SET)")
    print("=" * 75)
    print(f"  Warning Lead Time      : {metrics.warning_lead_time_hours} hour(s) ahead")
    print(f"  Optimal Decision Cutoff: {metrics.optimal_threshold:.4f}")
    print(f"  Test Accuracy          : {metrics.accuracy:.4f}")
    print(f"  Precision (PPV)        : {metrics.precision:.4f} (proportion of alerts that are genuine drops)")
    print(f"  Recall (Sensitivity)   : {metrics.recall:.4f} (proportion of actual drops successfully caught)")
    print(f"  F1-Score               : {metrics.f1_score:.4f}")
    print(f"  PR-AUC (Avg Precision) : {metrics.pr_auc:.4f}")
    print(f"  ROC-AUC                : {metrics.roc_auc:.4f}")
    print(f"  False Alarm Rate (FAR) : {metrics.false_alarm_rate:.4f} ({metrics.false_alarm_rate*100:.2f}%)")
    print(f"  Confusion Matrix       : TP={metrics.true_positives}, FP={metrics.false_positives}, TN={metrics.true_negatives}, FN={metrics.false_negatives}")
    print("=" * 75)

    # 7. Save Model Bundle and Artifacts
    os.makedirs(output_dir, exist_ok=True)
    bundle_path = os.path.join(output_dir, "solar_ramp_model.joblib")
    bundle = {
        "model": model,
        "scaler": scaler,
        "feature_names": features,
        "optimal_threshold": best_threshold,
        "forecast_horizon_hours": forecast_horizon,
        "rated_capacity_kw": rated_capacity_kw,
        "ramp_threshold_ratio": ramp_threshold_ratio,
        "target_col": target_col,
        "time_col": time_col,
    }
    joblib.dump(bundle, bundle_path)
    print(f"[SAVE] Serialized model bundle saved to: {bundle_path}")

    # Save metrics JSON
    metrics_path = os.path.join(output_dir, "ramp_metrics.json")
    with open(metrics_path, "w") as f:
        json.dump(asdict(metrics), f, indent=2)
    print(f"[SAVE] Metrics report saved to: {metrics_path}")

    # 8. Generate Visualizations
    generate_ramp_visualizations(
        test_df=test_df,
        time_col=time_col,
        target_col=target_col,
        y_test=y_test,
        test_probs=test_probs,
        test_preds=test_preds,
        feature_names=features,
        model=model,
        metrics=metrics,
        output_dir=output_dir,
    )

    print("[SUCCESS] Ramp Prediction Model execution completed successfully.\n")
    return asdict(metrics)


# =====================================================================
# 10. CLI EXECUTION ENTRY POINT
# =====================================================================

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SolarSaathi Supervised Solar Ramp Prediction")
    parser.add_argument("--data", type=str, default=None, help="Path to solar dataset CSV.")
    parser.add_argument("--time-col", type=str, default=None, help="Name of timestamp column.")
    parser.add_argument("--target", type=str, default=None, help="Name of target solar generation column.")
    parser.add_argument("--horizon", type=int, default=1, help="Forecast horizon in steps (default: 1 hour).")
    parser.add_argument("--capacity", type=float, default=5.0, help="Rated system capacity in kW (default: 5.0).")
    parser.add_argument("--ramp-ratio", type=float, default=0.20, help="Ramp threshold as fraction of capacity (default: 0.20).")
    parser.add_argument("--output", type=str, default="ramp_output", help="Output directory for model and plots.")

    args = parser.parse_args()

    run_ramp_pipeline(
        data_path=args.data,
        time_col=args.time_col,
        target_col=args.target,
        forecast_horizon=args.horizon,
        rated_capacity_kw=args.capacity,
        ramp_threshold_ratio=args.ramp_ratio,
        output_dir=args.output,
    )
