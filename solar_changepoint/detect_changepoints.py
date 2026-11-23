#!/usr/bin/env python3
"""SolarSaathi - Change Point Detection Module for Solar Generation Telemetry
=============================================================================
This module identifies significant changes in solar generation patterns over
time, such as sudden shifts (inverter trips, string dropouts, sensor faults)
or sustained changes (soiling accumulation, panel degradation, seasonal shifts).

Algorithms Implemented:
1. PELT (Pruned Exact Linear Time):
   An exact, offline dynamic programming algorithm for multiple change-point
   detection with O(N) expected time complexity. Uses Gaussian L2 (mean-shift)
   cost function with prefix-sum acceleration and configurable penalty (BIC/custom).
2. Two-Sided Online Sequential CUSUM:
   A strictly causal (no future lookahead) streaming change-point detector tracking
   cumulative deviations above (S+) and below (S-) a calibrated reference level.
3. Transient vs Sustained Shift Classifier:
   Separates transient meteorological dips (e.g. 1-2 day storm/cloudiness) from
   statistically significant sustained regime changes using Welch's t-test and
   reversion checks.

Author: SolarSaathi Senior Data Science Team
"""

import argparse
import json
import os
import sys
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Tuple, Union

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats


# =====================================================================
# 1. CORE STATISTICAL CHANGE-POINT ALGORITHMS (PELT & CUSUM)
# =====================================================================

class PELTChangePointDetector:
    """Pruned Exact Linear Time (PELT) change-point detector.

    Minimizes the penalized cost:
        sum_{i=1}^{K+1} C(y[tau_{i-1}:tau_i]) + beta * K

    For Gaussian L2 cost (mean change):
        C(y[s:t]) = sum_{j=s}^{t-1} (y_j - mu_{s:t})^2
                  = sum_{j=s}^{t-1} y_j^2 - (sum y_j)^2 / (t - s)

    Using cumulative prefix sums of y and y^2, any segment cost is computed in O(1).
    Candidates are pruned when: F(s) + C(y[s:t]) + K_const > F(t).
    """

    def __init__(self, min_size: int = 5, penalty: Optional[float] = None, penalty_multiplier: float = 2.0):
        """Args:
            min_size: Minimum number of samples allowed in a segment.
            penalty: Fixed penalty value (beta). If None, BIC penalty is computed.
            penalty_multiplier: Multiplier applied to BIC penalty: c * var * log(N).
        """
        self.min_size = max(2, min_size)
        self.penalty = penalty
        self.penalty_multiplier = penalty_multiplier

    def fit_predict(self, y: np.ndarray) -> List[int]:
        """Runs PELT on 1D series y and returns list of change-point indices (segment boundaries).
        Returned indices denote end of segments (1-indexed slice endpoints).
        """
        y = np.asarray(y, dtype=np.float64)
        n = len(y)
        if n < 2 * self.min_size:
            return [n]

        # Variance estimation for penalty scaling (using median absolute deviation of differences)
        diffs = np.diff(y)
        mad = np.median(np.abs(diffs - np.median(diffs)))
        estimated_std = max(float(mad * 1.4826), 1e-4)
        estimated_var = estimated_std ** 2

        # Penalty determination: BIC penalty default = beta * sigma^2 * log(N)
        if self.penalty is not None:
            beta = float(self.penalty)
        else:
            beta = float(self.penalty_multiplier * estimated_var * np.log(max(n, 2)))

        # Prefix sums for O(1) cost computation
        # P[i] = sum(y[0:i]), P2[i] = sum(y[0:i]^2)
        P = np.zeros(n + 1, dtype=np.float64)
        P2 = np.zeros(n + 1, dtype=np.float64)
        P[1:] = np.cumsum(y)
        P2[1:] = np.cumsum(y ** 2)

        def segment_cost(s: int, t: int) -> float:
            """O(1) L2 SSE cost for segment y[s:t]."""
            m = t - s
            if m <= 0:
                return 0.0
            sum_y = P[t] - P[s]
            sum_y2 = P2[t] - P2[s]
            cost = sum_y2 - (sum_y ** 2) / m
            return max(0.0, float(cost))

        # Dynamic programming initialization
        # F[t] = optimal cost for subproblem y[0:t]
        F = np.full(n + 1, np.inf, dtype=np.float64)
        F[0] = -beta
        # Path array: previous change point leading to optimal F[t]
        prev_cp = np.zeros(n + 1, dtype=np.int64)

        # Candidate change-point set R_t
        # Initially only {0}
        R = [0]

        for t in range(self.min_size, n + 1):
            candidates = [s for s in R if (t - s) >= self.min_size]
            if not candidates:
                continue

            best_val = np.inf
            best_s = candidates[0]

            for s in candidates:
                cost_st = segment_cost(s, t)
                total = F[s] + cost_st + beta
                if total < best_val:
                    best_val = total
                    best_s = s

            F[t] = best_val
            prev_cp[t] = best_s

            # Pruning step: keep s if F[s] + C(s, t) <= F[t] (with K=0 for L2 cost)
            new_R = []
            for s in R:
                if (t - s) < self.min_size:
                    # Candidates not yet eligible for testing at step t must not be pruned
                    new_R.append(s)
                elif F[s] + segment_cost(s, t) <= F[t]:
                    new_R.append(s)
            # Always add current point as candidate for future steps
            new_R.append(t)
            R = new_R

        # Backtrack optimal change points
        changepoints = []
        curr = n
        while curr > 0:
            changepoints.append(curr)
            curr = int(prev_cp[curr])
        changepoints.reverse()

        return changepoints


class OnlineCUSUMDetector:
    """Two-Sided Sequential CUSUM (Cumulative Sum) Detector.

    Strictly causal (no lookahead bias). Operates on streaming observations:
        S+[t] = max(0, S+[t-1] + (x[t] - mu_0) - k)
        S-[t] = max(0, S-[t-1] - (x[t] - mu_0) - k)

    Signals a change when S+[t] > h (upward shift) or S-[t] > h (downward shift).
    """

    def __init__(self, target_mean: float, target_std: float, slack_ratio: float = 0.5, threshold_ratio: float = 4.0):
        """Args:
            target_mean: In-control baseline mean (mu_0).
            target_std: In-control baseline standard deviation (sigma_0).
            slack_ratio: Allowance parameter k = slack_ratio * target_std (typically 0.5 sigma).
            threshold_ratio: Decision boundary h = threshold_ratio * target_std (typically 4.0 to 5.0 sigma).
        """
        self.mu_0 = float(target_mean)
        self.sigma_0 = max(float(target_std), 1e-4)
        self.k = float(slack_ratio * self.sigma_0)
        self.h = float(threshold_ratio * self.sigma_0)

        # State tracking
        self.s_pos = 0.0
        self.s_neg = 0.0
        self.sample_idx = 0
        self.history_s_pos: List[float] = []
        self.history_s_neg: List[float] = []
        self.alerts: List[Dict[str, Any]] = []

    def update(self, x: float, timestamp: Optional[Any] = None) -> Dict[str, Any]:
        """Ingests a single incoming telemetry value x_t without looking ahead."""
        deviation = x - self.mu_0
        self.s_pos = max(0.0, self.s_pos + deviation - self.k)
        self.s_neg = max(0.0, self.s_neg - deviation - self.k)

        self.history_s_pos.append(self.s_pos)
        self.history_s_neg.append(self.s_neg)

        alert_type = None
        if self.s_pos > self.h:
            alert_type = "UPWARD_SHIFT"
        elif self.s_neg > self.h:
            alert_type = "DOWNWARD_SHIFT"

        result = {
            "index": self.sample_idx,
            "timestamp": str(timestamp) if timestamp is not None else None,
            "value": float(x),
            "s_pos": round(float(self.s_pos), 4),
            "s_neg": round(float(self.s_neg), 4),
            "threshold": round(float(self.h), 4),
            "alert": alert_type,
        }

        if alert_type:
            self.alerts.append(result)
            # Reset cumulative sum after triggered alarm to detect subsequent shifts
            if alert_type == "UPWARD_SHIFT":
                self.s_pos = 0.0
            else:
                self.s_neg = 0.0

        self.sample_idx += 1
        return result


# =====================================================================
# 2. TRANSIENT VS SUSTAINED CLASSIFIER & DIAGNOSTICS
# =====================================================================

@dataclass
class ChangePointEvent:
    event_id: int
    change_index: int
    timestamp: str
    pre_segment_start: str
    pre_segment_end: str
    post_segment_start: str
    post_segment_end: str
    pre_mean: float
    post_mean: float
    pre_std: float
    post_std: float
    delta_mean: float
    pct_change: float
    shift_direction: str  # "UPWARD" | "DOWNWARD"
    p_value: float
    cohen_d: float
    event_type: str       # "SUSTAINED_STEP" | "TRANSIENT_DIP" | "GRADUAL_TREND" | "MODERATE_SHIFT"
    duration_days: float
    description: str


def classify_segments(
    series: pd.Series,
    changepoint_indices: List[int],
    timestamps: pd.Series,
    min_sustained_days: float = 3.0,
) -> List[ChangePointEvent]:
    """Analyzes segments demarcated by changepoint_indices and classifies each
    transition as sustained vs transient using statistical hypothesis testing.
    """
    events: List[ChangePointEvent] = []
    # changepoint_indices is a list of slice endpoints [end_seg1, end_seg2, ..., N]
    boundaries = [0] + changepoint_indices
    y_vals = series.values

    for i in range(1, len(boundaries) - 1):
        prev_start = boundaries[i - 1]
        split_idx = boundaries[i]
        next_end = boundaries[i + 1]

        pre_seg = y_vals[prev_start:split_idx]
        post_seg = y_vals[split_idx:next_end]

        if len(pre_seg) < 2 or len(post_seg) < 2:
            continue

        pre_m = float(np.mean(pre_seg))
        post_m = float(np.mean(post_seg))
        pre_s = float(np.std(pre_seg, ddof=1)) if len(pre_seg) > 1 else 0.0
        post_s = float(np.std(post_seg, ddof=1)) if len(post_seg) > 1 else 0.0

        delta_m = post_m - pre_m
        pct_chg = (delta_m / (abs(pre_m) + 1e-4)) * 100.0
        direction = "UPWARD" if delta_m > 0 else "DOWNWARD"

        # Welch's t-test (two samples with unequal variance)
        try:
            t_stat, p_val = stats.ttest_ind(pre_seg, post_seg, equal_var=False)
            p_val = float(p_val) if not np.isnan(p_val) else 1.0
        except Exception:
            p_val = 1.0

        # Cohen's d effect size
        pooled_std = np.sqrt(((len(pre_seg) - 1) * (pre_s ** 2) + (len(post_seg) - 1) * (post_s ** 2)) / max(len(pre_seg) + len(post_seg) - 2, 1))
        cohen_d = float(abs(delta_m) / max(pooled_std, 1e-4))

        # Duration in days of post segment
        ts_post_start = timestamps.iloc[split_idx]
        ts_post_end = timestamps.iloc[next_end - 1]
        try:
            duration_days = (pd.to_datetime(ts_post_end) - pd.to_datetime(ts_post_start)).total_seconds() / 86400.0
        except Exception:
            duration_days = float(len(post_seg))

        # Check for transient bounce-back: does segment i+1 return to pre_m?
        is_transient = False
        if i + 2 < len(boundaries):
            future_seg = y_vals[next_end:boundaries[i + 2]]
            if len(future_seg) >= 2:
                future_m = float(np.mean(future_seg))
                if abs(future_m - pre_m) < 0.25 * abs(delta_m) and duration_days <= min_sustained_days:
                    is_transient = True

        # Classification taxonomy
        if is_transient:
            event_type = "TRANSIENT_DIP"
            description = (
                f"Temporary fluctuation: mean dropped by {abs(pct_chg):.1f}% for {duration_days:.1f} days "
                f"before recovering to baseline."
            )
        elif p_val < 0.01 and cohen_d >= 0.8 and duration_days >= min_sustained_days:
            event_type = "SUSTAINED_STEP"
            description = (
                f"Significant sustained regime shift ({direction}): mean shifted from {pre_m:.2f} to {post_m:.2f} "
                f"({pct_chg:+.1f}%, p={p_val:.4e}, d={cohen_d:.2f}) over {duration_days:.1f} days."
            )
        elif p_val < 0.05:
            event_type = "MODERATE_SHIFT"
            description = (
                f"Moderate pattern shift ({direction}): mean moved by {pct_chg:+.1f}% "
                f"(p={p_val:.4f}) sustained for {duration_days:.1f} days."
            )
        else:
            event_type = "GRADUAL_TREND"
            description = (
                f"Subtle statistical variation (p={p_val:.3f}, d={cohen_d:.2f})."
            )

        events.append(
            ChangePointEvent(
                event_id=i,
                change_index=split_idx,
                timestamp=str(timestamps.iloc[split_idx]),
                pre_segment_start=str(timestamps.iloc[prev_start]),
                pre_segment_end=str(timestamps.iloc[split_idx - 1]),
                post_segment_start=str(timestamps.iloc[split_idx]),
                post_segment_end=str(timestamps.iloc[next_end - 1]),
                pre_mean=round(pre_m, 4),
                post_mean=round(post_m, 4),
                pre_std=round(pre_s, 4),
                post_std=round(post_s, 4),
                delta_mean=round(delta_m, 4),
                pct_change=round(pct_chg, 2),
                shift_direction=direction,
                p_value=round(p_val, 6),
                cohen_d=round(cohen_d, 4),
                event_type=event_type,
                duration_days=round(duration_days, 2),
                description=description,
            )
        )

    return events


# =====================================================================
# 3. HIGH-FIDELITY SYNTHETIC ROOFTOP DATA GENERATOR (WHEN NO CSV EXISTS)
# =====================================================================

def generate_benchmark_solar_dataset(days: int = 90, rated_capacity_kw: float = 5.0) -> pd.DataFrame:
    """Generates a realistic 90-day hourly rooftop solar dataset with clear
    operational events for change-point evaluation:
    - Days 0-25: Normal operational baseline.
    - Day 25-45: Sustained 30% reduction (inverter string dropout).
    - Day 46: Inverter maintenance & repair (recovery to baseline).
    - Days 55-56: 2-day transient storm/cloud event (temporary dip, NOT sustained).
    - Days 70-90: Heavy seasonal dust/soiling accumulation (sustained 18% reduction).
    """
    np.random.seed(42)
    start_date = pd.Timestamp("2026-08-01 00:00:00")
    total_hours = days * 24
    timestamps = pd.date_range(start=start_date, periods=total_hours, freq="h")

    hour = timestamps.hour.values
    day_idx = np.arange(total_hours) // 24

    # Clear-sky irradiance curve
    solar_elevation = np.maximum(0.0, np.sin(np.pi * (hour - 6) / 12.0))
    solar_elevation[hour < 6] = 0.0
    solar_elevation[hour > 18] = 0.0

    base_ghi = solar_elevation * 950.0
    # Stochastic cloud variations
    cloud_noise = np.random.uniform(0.85, 1.05, size=total_hours)
    ghi = np.maximum(0.0, base_ghi * cloud_noise)
    dni = np.maximum(0.0, ghi * 0.75 * solar_elevation)
    dhi = np.maximum(0.0, ghi - dni * solar_elevation)

    # Ambient and module temperature
    amb_temp = 22.0 + 10.0 * np.sin(np.pi * (hour - 9) / 12.0) + np.random.normal(0, 1.5, total_hours)
    mod_temp = amb_temp + (ghi / 800.0) * 25.0

    # Ideal expected generation
    # Temp coefficient = -0.4%/C above 25C
    temp_derate = 1.0 - 0.004 * np.maximum(0.0, mod_temp - 25.0)
    expected_gen = (ghi / 1000.0) * rated_capacity_kw * temp_derate

    # Operational Health Multiplier
    health = np.ones(total_hours, dtype=np.float64)

    for i in range(total_hours):
        d = day_idx[i]
        # Injected Event 1: String Dropout (Days 25 to 45)
        if 25 <= d <= 45:
            health[i] = 0.70  # 30% drop in capacity
        # Injected Event 2: Transient 2-day storm (Days 55 to 56)
        elif 55 <= d <= 56:
            ghi[i] *= 0.35   # Cloud cover, but health ratio intact
        # Injected Event 3: Heavy Soiling (Days 70 to 90)
        elif d >= 70:
            health[i] = 0.82  # Sustained 18% loss due to dust/soiling

    actual_gen = np.maximum(0.0, expected_gen * health + np.random.normal(0, 0.05, total_hours))
    actual_gen[ghi < 10.0] = 0.0

    df = pd.DataFrame({
        "timestamp": timestamps,
        "generation_kw": np.round(actual_gen, 4),
        "ghi_w_m2": np.round(ghi, 2),
        "dni_w_m2": np.round(dni, 2),
        "dhi_w_m2": np.round(dhi, 2),
        "ambient_temp_c": np.round(amb_temp, 2),
        "module_temp_c": np.round(mod_temp, 2),
    })

    return df


# =====================================================================
# 4. DATASET INGESTION, CHRONOLOGICAL SORTING & FREQUENCY CHECK
# =====================================================================

def load_and_preprocess_solar_data(
    data_path: Optional[str] = None,
    time_col: Optional[str] = None,
    target_col: Optional[str] = None,
) -> Tuple[pd.DataFrame, str, str]:
    """Loads, verifies, chronologically sorts, and pre-processes solar telemetry."""
    if data_path and os.path.exists(data_path):
        print(f"[DATA] Loading dataset from: '{data_path}'...")
        df = pd.read_csv(data_path)
    else:
        print("[DATA] No valid external dataset path provided. Generating 90-day benchmark rooftop dataset...")
        df = generate_benchmark_solar_dataset(days=90, rated_capacity_kw=5.0)

    # 1. Detect timestamp column
    if time_col is None or time_col not in df.columns:
        possible_time_cols = ["timestamp", "datetime", "date", "time", "Date", "Timestamp"]
        found_time = next((c for c in possible_time_cols if c in df.columns), None)
        if not found_time:
            # Fallback: scan for parseable string/object column
            for col in df.columns:
                try:
                    pd.to_datetime(df[col].iloc[:10])
                    found_time = col
                    break
                except Exception:
                    continue
        if not found_time:
            raise ValueError(f"Could not automatically detect timestamp column in: {df.columns.tolist()}")
        time_col = found_time

    # 2. Detect generation target column
    if target_col is None or target_col not in df.columns:
        possible_targets = [
            "generation_kw", "solar_generation", "power_kw", "actual_generation",
            "generation", "power", "solar_power", "pv_power"
        ]
        found_target = next((c for c in possible_targets if c in df.columns), None)
        if not found_target:
            num_cols = df.select_dtypes(include=[np.number]).columns.tolist()
            if num_cols:
                found_target = num_cols[-1]
            else:
                raise ValueError("No numeric solar generation target column found.")
        target_col = found_target

    print(f"[DATA] Timestamp Column: '{time_col}', Target Column: '{target_col}'")

    # 3. Chronological sorting and cleaning
    df[time_col] = pd.to_datetime(df[time_col], errors="coerce")
    df = df.dropna(subset=[time_col, target_col]).sort_values(by=time_col).reset_index(drop=True)
    df = df.drop_duplicates(subset=[time_col]).reset_index(drop=True)

    # 4. Verify sampling frequency and gaps
    time_diffs = df[time_col].diff().dropna()
    if not time_diffs.empty:
        median_freq = time_diffs.median()
        print(f"[DATA] Inferred sampling frequency: {median_freq}")
        gap_count = (time_diffs > 2 * median_freq).sum()
        if gap_count > 0:
            print(f"[DATA] Notice: Found {gap_count} timestamp gap(s) exceeding 2x sampling interval.")

    # 5. Clean invalid measurements
    df[target_col] = np.maximum(0.0, df[target_col].astype(float))

    return df, time_col, target_col


# =====================================================================
# 5. DERIVATION OF TIME-SERIES REPRESENTATIONS FOR CHANGE POINT DETECTION
# =====================================================================

def prepare_solar_metrics_for_cpd(
    df: pd.DataFrame, time_col: str, target_col: str
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Prepares solar telemetry for change-point detection.
    Raw generation contains strong diurnal periodicity (night is 0 kW).
    Applying CPD directly to raw hourly data would falsely mark every day/night transition!

    We prepare:
    1. Daily Aggregated Metrics (Energy kWh, Peak kW, Daily PR Proxy).
    2. Daylight Hourly Normalized Residuals (filtered to sunlight hours).
    """
    df_copy = df.copy()
    df_copy["date"] = df_copy[time_col].dt.date

    # Check for GHI to compute Performance Ratio
    has_ghi = "ghi_w_m2" in df_copy.columns
    if has_ghi:
        df_copy["exp_power_kw"] = (df_copy["ghi_w_m2"] / 1000.0) * 5.0
    else:
        df_copy["exp_power_kw"] = 1.0

    # Daily aggregation
    daily_groups = df_copy.groupby("date")
    daily_energy_kwh = daily_groups[target_col].sum()
    daily_peak_kw = daily_groups[target_col].max()
    daily_exp_energy = daily_groups["exp_power_kw"].sum() if has_ghi else None

    daily_df = pd.DataFrame({
        "date": pd.to_datetime(list(daily_groups.groups.keys())),
        "daily_energy_kwh": daily_energy_kwh.values,
        "daily_peak_kw": daily_peak_kw.values,
    })

    if has_ghi and daily_exp_energy is not None:
        daily_df["daily_pr"] = np.round(
            daily_df["daily_energy_kwh"] / np.maximum(daily_exp_energy.values, 0.5), 4
        )
    else:
        # Standardized rolling mean if no irradiance is present
        daily_df["daily_pr"] = daily_df["daily_energy_kwh"] / max(daily_df["daily_energy_kwh"].mean(), 1e-4)

    daily_df = daily_df.sort_values(by="date").reset_index(drop=True)

    # Daylight hourly subset
    if has_ghi:
        daylight_df = df_copy[df_copy["ghi_w_m2"] > 50.0].copy()
    else:
        daylight_df = df_copy[(df_copy[time_col].dt.hour >= 7) & (df_copy[time_col].dt.hour <= 17)].copy()

    daylight_df["power_ratio"] = daylight_df[target_col] / np.maximum(daylight_df["exp_power_kw"], 0.1)
    daylight_df = daylight_df.reset_index(drop=True)

    return daily_df, daylight_df


# =====================================================================
# 6. VISUALIZATION ENGINE
# =====================================================================

def generate_diagnostic_visualizations(
    daily_df: pd.DataFrame,
    events: List[ChangePointEvent],
    cusum_results: List[Dict[str, Any]],
    output_dir: str,
):
    """Generates comprehensive engineering visualizations:
    1. changepoint_daily_series.png: Daily energy and PR with PELT change points & segment means.
    2. changepoint_cusum_chart.png: Two-sided online CUSUM cumulative path with thresholds.
    3. changepoint_distributions.png: Pre vs post segment distribution boxplots.
    """
    os.makedirs(output_dir, exist_ok=True)
    dates = pd.to_datetime(daily_df["date"])

    # -------------------------------------------------------------
    # Plot 1: Daily Generation & Performance Ratio with Change Points
    # -------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(14, 8), sharex=True)

    # Subplot 1: Daily Energy
    ax1.plot(dates, daily_df["daily_energy_kwh"], label="Daily Energy (kWh)", color="#2563eb", lw=1.8, marker="o", ms=3)
    ax1.set_ylabel("Daily Generation (kWh)", fontsize=11, fontweight="bold")
    ax1.grid(True, linestyle="--", alpha=0.5)
    ax1.set_title("SolarSaathi - Change Point Detection on Rooftop Solar Generation", fontsize=13, fontweight="bold")

    # Subplot 2: Daily Performance Ratio
    ax2.plot(dates, daily_df["daily_pr"], label="Daily Performance Ratio (PR)", color="#059669", lw=1.8, marker="s", ms=3)
    ax2.set_ylabel("Performance Ratio Proxy", fontsize=11, fontweight="bold")
    ax2.set_xlabel("Date", fontsize=11, fontweight="bold")
    ax2.grid(True, linestyle="--", alpha=0.5)

    # Highlight change points
    for ev in events:
        cp_date = pd.to_datetime(ev.timestamp)
        color = "#dc2626" if ev.event_type == "SUSTAINED_STEP" else "#d97706"
        linestyle = "-" if ev.event_type == "SUSTAINED_STEP" else "--"

        ax1.axvline(cp_date, color=color, linestyle=linestyle, lw=2.0, alpha=0.85)
        ax2.axvline(cp_date, color=color, linestyle=linestyle, lw=2.0, alpha=0.85)

        # Annotate event type on ax1
        ax1.annotate(
            f"{ev.event_type}\n({ev.pct_change:+.1f}%)",
            xy=(cp_date, daily_df["daily_energy_kwh"].max() * 0.88),
            xytext=(10, 0),
            textcoords="offset points",
            fontsize=8,
            fontweight="bold",
            color=color,
            bbox=dict(boxstyle="round,pad=0.2", facecolor="white", edgecolor=color, alpha=0.9),
        )

    # Draw segment means for PR on ax2
    prev_idx = 0
    for ev in events:
        seg_idx = ev.change_index
        seg_mean = daily_df["daily_pr"].iloc[prev_idx:seg_idx].mean()
        seg_dates = dates.iloc[prev_idx:seg_idx]
        if len(seg_dates) > 0:
            ax2.hlines(seg_mean, seg_dates.iloc[0], seg_dates.iloc[-1], color="#111827", lw=2.2, linestyle=":")
        prev_idx = seg_idx

    if prev_idx < len(daily_df):
        seg_mean = daily_df["daily_pr"].iloc[prev_idx:].mean()
        seg_dates = dates.iloc[prev_idx:]
        ax2.hlines(seg_mean, seg_dates.iloc[0], seg_dates.iloc[-1], color="#111827", lw=2.2, linestyle=":", label="Segment Mean")

    ax1.legend(loc="upper right")
    ax2.legend(loc="upper right")
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    plt.tight_layout()
    plot1_path = os.path.join(output_dir, "changepoint_daily_series.png")
    fig.savefig(plot1_path, dpi=200)
    plt.close(fig)
    print(f"[PLOT] Saved daily series change-point plot: {plot1_path}")

    # -------------------------------------------------------------
    # Plot 2: Online CUSUM Control Chart
    # -------------------------------------------------------------
    if cusum_results:
        fig, ax = plt.subplots(figsize=(14, 5))
        sample_indices = [r["index"] for r in cusum_results]
        s_pos = [r["s_pos"] for r in cusum_results]
        s_neg = [r["s_neg"] for r in cusum_results]
        h = cusum_results[0]["threshold"]

        ax.plot(sample_indices, s_pos, label="S+ (Upward Cumulative Sum)", color="#2563eb", lw=1.8)
        ax.plot(sample_indices, s_neg, label="S- (Downward Cumulative Sum)", color="#dc2626", lw=1.8)
        ax.axhline(h, color="#991b1b", linestyle="--", lw=1.8, label=f"Decision Threshold h ({h:.2f})")

        # Mark alerts
        for r in cusum_results:
            if r["alert"]:
                ax.plot(r["index"], h, marker="X", color="#b91c1c", ms=8)
                ax.annotate(
                    f"{r['alert']}\n(idx={r['index']})",
                    xy=(r["index"], h),
                    xytext=(-15, 12),
                    textcoords="offset points",
                    fontsize=8,
                    fontweight="bold",
                    color="#b91c1c",
                )

        ax.set_title("SolarSaathi - Two-Sided Online CUSUM Control Chart (Streaming Change Detection)", fontsize=12, fontweight="bold")
        ax.set_xlabel("Sample Day Index (Causal Streaming Order)", fontsize=10, fontweight="bold")
        ax.set_ylabel("Cumulative Sum Statistic", fontsize=10, fontweight="bold")
        ax.grid(True, linestyle="--", alpha=0.5)
        ax.legend(loc="upper left")
        plt.tight_layout()
        plot2_path = os.path.join(output_dir, "changepoint_cusum_chart.png")
        fig.savefig(plot2_path, dpi=200)
        plt.close(fig)
        print(f"[PLOT] Saved CUSUM control chart: {plot2_path}")

    # -------------------------------------------------------------
    # Plot 3: Segment Distribution Shift Comparison
    # -------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(10, 5))
    segment_data = []
    segment_labels = []

    boundaries = [0] + [e.change_index for e in events] + [len(daily_df)]
    for i in range(len(boundaries) - 1):
        s_idx, e_idx = boundaries[i], boundaries[i + 1]
        vals = daily_df["daily_pr"].iloc[s_idx:e_idx].values
        start_d = str(daily_df["date"].iloc[s_idx])[:10]
        end_d = str(daily_df["date"].iloc[e_idx - 1])[:10]
        segment_data.append(vals)
        segment_labels.append(f"Regime {i + 1}\n({start_d} to {end_d})")

    bp = ax.boxplot(segment_data, tick_labels=segment_labels, patch_artist=True)
    palette = ["#93c5fd", "#fca5a5", "#86efac", "#fde047", "#c4b5fd"]
    for idx, patch in enumerate(bp['boxes']):
        patch.set_facecolor(palette[idx % len(palette)])

    ax.set_title("Performance Ratio Distribution Shift Across Identified Regimes", fontsize=12, fontweight="bold")
    ax.set_ylabel("Daily Performance Ratio", fontsize=10, fontweight="bold")
    ax.grid(True, linestyle="--", alpha=0.5, axis="y")
    plt.tight_layout()
    plot3_path = os.path.join(output_dir, "changepoint_distributions.png")
    fig.savefig(plot3_path, dpi=200)
    plt.close(fig)
    print(f"[PLOT] Saved regime distribution boxplot: {plot3_path}")


# =====================================================================
# 7. HIGH-LEVEL REUSABLE INFERENCE FUNCTIONS FOR BACKEND INTEGRATION
# =====================================================================

def detect_solar_changepoints_offline(
    daily_df: pd.DataFrame,
    metric_col: str = "daily_pr",
    min_segment_days: int = 5,
    penalty_multiplier: float = 2.0,
) -> Tuple[List[int], List[ChangePointEvent]]:
    """Runs retrospective PELT change-point detection on aggregated daily metrics.

    Args:
        daily_df: DataFrame with 'date' and the target metric column.
        metric_col: Target metric column (default: 'daily_pr').
        min_segment_days: Minimum days per segment (avoids micro-noise).
        penalty_multiplier: BIC penalty scalar.

    Returns:
        (changepoint_indices, classified_events)
    """
    series = daily_df[metric_col]
    pelt = PELTChangePointDetector(min_size=min_segment_days, penalty_multiplier=penalty_multiplier)
    cp_indices = pelt.fit_predict(series.values)

    events = classify_segments(
        series=series,
        changepoint_indices=cp_indices,
        timestamps=daily_df["date"],
        min_sustained_days=float(min_segment_days),
    )

    return cp_indices, events


def monitor_solar_stream_cusum(
    daily_df: pd.DataFrame,
    metric_col: str = "daily_pr",
    baseline_days: int = 20,
    slack_ratio: float = 0.5,
    threshold_ratio: float = 4.0,
) -> List[Dict[str, Any]]:
    """Simulates online sequential CUSUM monitoring without any future lookahead.

    Calibrates baseline mu_0 and sigma_0 on the initial in-control period (baseline_days),
    then sequentially processes each day one at a time.
    """
    y = daily_df[metric_col].values
    timestamps = daily_df["date"].values

    init_period = min(baseline_days, len(y) // 2)
    mu_0 = float(np.mean(y[:init_period]))
    sigma_0 = float(np.std(y[:init_period], ddof=1))

    detector = OnlineCUSUMDetector(
        target_mean=mu_0,
        target_std=sigma_0,
        slack_ratio=slack_ratio,
        threshold_ratio=threshold_ratio,
    )

    stream_records = []
    for i in range(len(y)):
        rec = detector.update(x=y[i], timestamp=timestamps[i])
        stream_records.append(rec)

    return stream_records


# =====================================================================
# 8. COMPLETE PIPELINE ORCHESTRATION & REPORTING
# =====================================================================

def run_changepoint_pipeline(
    data_path: Optional[str] = None,
    time_col: Optional[str] = None,
    target_col: Optional[str] = None,
    min_segment_days: int = 5,
    penalty_multiplier: float = 2.0,
    output_dir: str = "changepoint_output",
) -> Dict[str, Any]:
    """Orchestrates end-to-end Change Point Detection for SolarSaathi."""
    print("=" * 75)
    print(" SolarSaathi - Change Point Detection Module for Solar PV Telemetry")
    print("=" * 75)

    # 1. Ingest and preprocess
    df, time_col, target_col = load_and_preprocess_solar_data(data_path, time_col, target_col)

    # 2. Derive Daily Aggregated Metrics & Normalized Daylight Features
    daily_df, daylight_df = prepare_solar_metrics_for_cpd(df, time_col, target_col)
    print(f"[PREP] Daily aggregated time-series created: {len(daily_df)} days.")

    # 3. Offline Retrospective PELT Detection
    print(f"[PELT] Running PELT change-point detection (min_segment_days={min_segment_days}, penalty_multiplier={penalty_multiplier})...")
    cp_indices, events = detect_solar_changepoints_offline(
        daily_df=daily_df,
        metric_col="daily_pr",
        min_segment_days=min_segment_days,
        penalty_multiplier=penalty_multiplier,
    )

    # 4. Online Sequential CUSUM Monitoring
    print("[CUSUM] Running online two-sided CUSUM streaming simulation...")
    cusum_results = monitor_solar_stream_cusum(
        daily_df=daily_df,
        metric_col="daily_pr",
        baseline_days=20,
        slack_ratio=0.5,
        threshold_ratio=4.0,
    )

    # 5. Diagnostic Reporting (Unsupervised / No invented labels)
    print("\n" + "=" * 75)
    print(" CHANGE POINT DETECTION REPORT")
    print("=" * 75)
    print(f"Total Monitoring Duration   : {len(daily_df)} days ({len(df)} hourly observations)")
    print(f"Total Change Points Detected: {len(events)}")

    for ev in events:
        print(f"\n[EVENT {ev.event_id}] {ev.timestamp[:10]} | Type: {ev.event_type} ({ev.shift_direction})")
        print(f"  Pre-Mean : {ev.pre_mean:.3f} -> Post-Mean: {ev.post_mean:.3f} ({ev.pct_change:+.1f}%)")
        print(f"  Duration : {ev.duration_days:.1f} days | Welch t-test p-value: {ev.p_value:.4e} | Cohen's d: {ev.cohen_d:.2f}")
        print(f"  Diagnosis: {ev.description}")

    # Limitations & Operational Caveat Notice
    caveat_text = (
        "Statistical change-point detection isolates significant shifts in generation behavior. "
        "It does not independently establish hardware breakdown or equipment root cause without "
        "in-situ physical verification, inverter error codes, or string I-V curve tracing."
    )
    print(f"\n[NOTE / CAVEAT]:\n  {caveat_text}\n" + "=" * 75)

    # 6. Save outputs to CSV and JSON
    os.makedirs(output_dir, exist_ok=True)
    events_dicts = [asdict(e) for e in events]

    csv_path = os.path.join(output_dir, "changepoints.csv")
    if events_dicts:
        pd.DataFrame(events_dicts).to_csv(csv_path, index=False)
    else:
        pd.DataFrame(columns=list(ChangePointEvent.__annotations__.keys())).to_csv(csv_path, index=False)
    print(f"[SAVE] Saved detected change points to: {csv_path}")

    json_path = os.path.join(output_dir, "changepoints.json")
    report_dict = {
        "status": "success",
        "evaluation_type": "unsupervised_statistical_change_detection",
        "ground_truth_available": False,
        "total_days_evaluated": len(daily_df),
        "total_hourly_samples": len(df),
        "total_events_detected": len(events),
        "pelt_parameters": {
            "min_segment_days": min_segment_days,
            "penalty_multiplier": penalty_multiplier,
            "cost_function": "Gaussian L2 mean-shift",
        },
        "online_cusum_parameters": {
            "slack_ratio": 0.5,
            "threshold_ratio": 4.0,
            "decision_rule": "two_sided_cumulative_sum",
        },
        "detected_events": events_dicts,
        "operational_caveat": caveat_text,
    }
    with open(json_path, "w") as f:
        json.dump(report_dict, f, indent=2)
    print(f"[SAVE] Saved report JSON to: {json_path}")

    # 7. Generate Visualizations
    generate_diagnostic_visualizations(daily_df, events, cusum_results, output_dir)

    print("[SUCCESS] Change Point Detection pipeline completed successfully.\n")
    return report_dict


# =====================================================================
# 9. CLI ENTRY POINT
# =====================================================================

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SolarSaathi Change Point Detection for Solar PV Systems")
    parser.add_argument("--data", type=str, default=None, help="Path to solar dataset CSV.")
    parser.add_argument("--time-col", type=str, default=None, help="Name of timestamp column.")
    parser.add_argument("--target", type=str, default=None, help="Name of target solar generation column.")
    parser.add_argument("--min-segment-days", type=int, default=5, help="Minimum days per segment.")
    parser.add_argument("--penalty-mult", type=float, default=2.0, help="BIC penalty multiplier for PELT.")
    parser.add_argument("--output", type=str, default="changepoint_output", help="Directory to save outputs and plots.")

    args = parser.parse_args()

    run_changepoint_pipeline(
        data_path=args.data,
        time_col=args.time_col,
        target_col=args.target,
        min_segment_days=args.min_segment_days,
        penalty_multiplier=args.penalty_mult,
        output_dir=args.output,
    )
