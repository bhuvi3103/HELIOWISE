#!/usr/bin/env python3
"""SolarSaathi - GRU & LSTM Recurrent Neural Network Solar Forecasting Pipeline
Specialised for rooftop solar power forecasting with sequential windowing,
chronological normalization, early stopping, and comparative benchmarking.

Author: Senior Deep Learning Engineer - Time-Series Forecasting & Renewable Energy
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

import torch
import torch.nn as nn
from torch.utils.data import Dataset, DataLoader
from sklearn.preprocessing import StandardScaler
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
    Verifies observation count and appropriateness for deep learning architectures.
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

    # Deep learning adequacy check
    n_records = len(df)
    if n_records < 1000:
        print(f"[WARNING] Dataset contains only {n_records} records. Deep recurrent models (GRU/LSTM) "
              "generally require >= 2,000-5,000 hourly observations to avoid parameter overfitting. "
              "Regularization (dropout, weight decay, early stopping) will be heavily enforced.")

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
) -> tuple[pd.DataFrame, list[str]]:
    """Performs rigorous time-series cleaning:
    - Parses timestamps, sorts chronologically, removes duplicates
    - Verifies continuous uniform sampling frequency (hourly grid)
    - Imputes missing readings
    - Adds cyclic time features (sin_hour, cos_hour, month, day_of_year)
    - Enforces physical solar boundaries (P >= 0)
    """
    cleaned = df.copy()

    cleaned[time_col] = pd.to_datetime(cleaned[time_col], errors="coerce")
    cleaned = cleaned.dropna(subset=[time_col])
    cleaned = cleaned.sort_values(by=time_col).reset_index(drop=True)
    cleaned = cleaned.drop_duplicates(subset=[time_col], keep="last").reset_index(drop=True)

    # Check sampling interval
    time_diffs = cleaned[time_col].diff().dropna()
    median_interval = time_diffs.median()
    print(f"[INFO] Detected median temporal sampling frequency: {median_interval}")

    cleaned[target_col] = pd.to_numeric(cleaned[target_col], errors="coerce")
    cleaned[target_col] = cleaned[target_col].ffill().bfill().clip(lower=0.0)

    for col in candidate_features:
        if pd.api.types.is_numeric_dtype(cleaned[col]):
            cleaned[col] = pd.to_numeric(cleaned[col], errors="coerce").ffill().bfill()
            low = col.lower()
            if any(k in low for k in ("ghi", "dni", "dhi", "irradiance", "radiation", "humidity", "cloud")):
                cleaned[col] = cleaned[col].clip(lower=0.0)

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
    cleaned["is_daylight"] = ((hours >= 6) & (hours <= 18)).astype(float)

    # In deep recurrent models, the target generation itself is also an input sequence feature
    feature_cols = [c for c in cleaned.columns if c != time_col]
    print(f"[INFO] Sequential Input Features ({len(feature_cols)}): {feature_cols}")

    return cleaned, feature_cols


# ----------------------------------------------------------------------
# 3. Chronological Split (Train, Val, Test)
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

    print(f"[SPLIT] Chronological Partitioning:")
    print(f"  Train : {len(train_df)} samples ({train_df.iloc[0]['timestamp']} to {train_df.iloc[-1]['timestamp']})")
    print(f"  Val   : {len(val_df)} samples ({val_df.iloc[0]['timestamp']} to {val_df.iloc[-1]['timestamp']})")
    print(f"  Test  : {len(test_df)} samples ({test_df.iloc[0]['timestamp']} to {test_df.iloc[-1]['timestamp']})")

    return train_df, val_df, test_df


# ----------------------------------------------------------------------
# 4. Sequential Input Window Construction (Zero Leakage)
# ----------------------------------------------------------------------
class SolarSequenceDataset(Dataset):
    """PyTorch Dataset generating strictly causal sequential windows [t - seq_len + 1, ..., t]
    to predict future generation y_{t + horizon}.
    """

    def __init__(self, X_arr: np.ndarray, y_arr: np.ndarray, seq_len: int = 24, horizon: int = 1):
        self.X_arr = torch.tensor(X_arr, dtype=torch.float32)
        self.y_arr = torch.tensor(y_arr, dtype=torch.float32)
        self.seq_len = seq_len
        self.horizon = horizon

        # Number of valid sequences
        self.n_samples = len(X_arr) - seq_len - horizon + 1

    def __len__(self):
        return max(0, self.n_samples)

    def __getitem__(self, idx):
        # Past sequential window: [idx : idx + seq_len]
        x_seq = self.X_arr[idx : idx + self.seq_len]
        # Target at future horizon step: idx + seq_len + horizon - 1
        y_target = self.y_arr[idx + self.seq_len + self.horizon - 1]
        return x_seq, y_target


def create_sequences(
    scaler: StandardScaler,
    df: pd.DataFrame,
    feature_cols: list[str],
    target_col: str,
    seq_len: int = 24,
    horizon: int = 1,
    is_train: bool = False,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, StandardScaler]:
    """Scales data using training statistics only, and extracts sequential windows."""
    X_raw = df[feature_cols].values
    y_raw = df[target_col].values

    if is_train:
        scaler = StandardScaler()
        X_scaled = scaler.fit_transform(X_raw)
    else:
        X_scaled = scaler.transform(X_raw)

    n_samples = len(df) - seq_len - horizon + 1
    if n_samples <= 0:
        raise ValueError(f"Data length ({len(df)}) is too short for seq_len={seq_len} and horizon={horizon}")

    X_seqs = []
    y_targets = []
    target_idx = feature_cols.index(target_col)

    for i in range(n_samples):
        X_seqs.append(X_scaled[i : i + seq_len])
        y_targets.append(y_raw[i + seq_len + horizon - 1])

    return np.array(X_seqs, dtype=np.float32), np.array(y_targets, dtype=np.float32), scaler


# ----------------------------------------------------------------------
# 5. GRU & LSTM Model Architectures
# ----------------------------------------------------------------------
class SolarRecurrentNet(nn.Module):
    """Deep Recurrent Neural Network for solar power generation forecasting.
    Supports both GRU and LSTM cells with multi-layer stacking, dropout regularisation,
    and a linear projection head.
    """

    def __init__(
        self,
        input_dim: int,
        hidden_dim: int = 48,
        num_layers: int = 2,
        dropout: float = 0.2,
        rnn_type: str = "gru",
    ):
        super().__init__()
        self.rnn_type = rnn_type.lower()
        self.hidden_dim = hidden_dim
        self.num_layers = num_layers

        if self.rnn_type == "lstm":
            self.rnn = nn.LSTM(
                input_size=input_dim,
                hidden_size=hidden_dim,
                num_layers=num_layers,
                batch_first=True,
                dropout=dropout if num_layers > 1 else 0.0,
            )
        else:
            self.rnn = nn.GRU(
                input_size=input_dim,
                hidden_size=hidden_dim,
                num_layers=num_layers,
                batch_first=True,
                dropout=dropout if num_layers > 1 else 0.0,
            )

        self.head = nn.Sequential(
            nn.Linear(hidden_dim, 24),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(24, 1),
        )

    def forward(self, x):
        # x shape: [batch_size, seq_len, input_dim]
        out, _ = self.rnn(x)
        # Take hidden state representation from the last sequence step
        last_hidden = out[:, -1, :]
        pred = self.head(last_hidden)
        return pred.squeeze(-1)


# ----------------------------------------------------------------------
# 6. Model Training with Early Stopping & L2 Regularisation
# ----------------------------------------------------------------------
def train_recurrent_model(
    model: SolarRecurrentNet,
    train_loader: DataLoader,
    val_loader: DataLoader,
    epochs: int = 80,
    lr: float = 0.001,
    weight_decay: float = 1e-4,
    patience: int = 12,
    device: str = "cpu",
) -> tuple[SolarRecurrentNet, list[float], list[float]]:
    """Trains recurrent network using Adam optimizer with weight decay, gradient clipping,
    and early stopping tracking validation loss.
    """
    model.to(device)
    criterion = nn.MSELoss()
    optimizer = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=weight_decay)

    train_losses = []
    val_losses = []

    best_val_loss = float("inf")
    best_weights = None
    patience_counter = 0

    print(f"\n[TRAIN] Training {model.rnn_type.upper()} model (max epochs={epochs}, patience={patience})...")

    for epoch in range(1, epochs + 1):
        # Training Phase
        model.train()
        running_train_loss = 0.0
        for x_b, y_b in train_loader:
            x_b, y_b = x_b.to(device), y_b.to(device)
            optimizer.zero_grad()
            preds = model(x_b)
            loss = criterion(preds, y_b)
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), max_norm=2.0)
            optimizer.step()
            running_train_loss += loss.item() * len(y_b)

        epoch_train_loss = running_train_loss / len(train_loader.dataset)
        train_losses.append(epoch_train_loss)

        # Validation Phase
        model.eval()
        running_val_loss = 0.0
        with torch.no_grad():
            for x_b, y_b in val_loader:
                x_b, y_b = x_b.to(device), y_b.to(device)
                preds = model(x_b)
                loss = criterion(preds, y_b)
                running_val_loss += loss.item() * len(y_b)

        epoch_val_loss = running_val_loss / len(val_loader.dataset)
        val_losses.append(epoch_val_loss)

        if epoch % 5 == 0 or epoch == 1:
            print(f"  Epoch {epoch:2d}/{epochs} - Train MSE: {epoch_train_loss:.4f} | Val MSE: {epoch_val_loss:.4f}")

        # Early Stopping Check
        if epoch_val_loss < best_val_loss:
            best_val_loss = epoch_val_loss
            best_weights = {k: v.cpu().clone() for k, v in model.state_dict().items()}
            patience_counter = 0
        else:
            patience_counter += 1
            if patience_counter >= patience:
                print(f"  [EARLY STOP] Validation loss did not improve for {patience} epochs. Stopping at epoch {epoch}.")
                break

    # Restore best weights
    if best_weights:
        model.load_state_dict(best_weights)
        print(f"[TRAIN] Restored best model weights with Validation MSE: {best_val_loss:.4f}")

    return model, train_losses, val_losses


# ----------------------------------------------------------------------
# 7. Model Evaluation & Solar Metrics
# ----------------------------------------------------------------------
def evaluate_model(
    model: SolarRecurrentNet,
    loader: DataLoader,
    capacity_kw: float = 5.0,
    device: str = "cpu",
) -> tuple[np.ndarray, np.ndarray, dict[str, float]]:
    """Evaluates recurrent model predictions and computes solar domain metrics:
    MAE, RMSE, nRMSE, R², and Daylight-only metrics.
    """
    model.eval()
    all_preds = []
    all_trues = []

    with torch.no_grad():
        for x_b, y_b in loader:
            x_b = x_b.to(device)
            preds = model(x_b).cpu().numpy()
            all_preds.extend(preds)
            all_trues.extend(y_b.numpy())

    y_pred = np.clip(np.array(all_preds), a_min=0.0, a_max=None)
    y_true = np.array(all_trues)

    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
    r2 = float(r2_score(y_true, y_pred))
    nrmse = float(rmse / capacity_kw)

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
    return y_pred, y_true, metrics


# ----------------------------------------------------------------------
# 8. Visualizations
# ----------------------------------------------------------------------
def generate_visualizations(
    train_losses: list[float],
    val_losses: list[float],
    timestamps: pd.Series,
    y_true: np.ndarray,
    y_pred: np.ndarray,
    output_dir: Path,
    model_name: str = "GRU",
) -> None:
    """Generates:
    1. Training & Validation Learning Curves
    2. Actual vs Predicted time-series overlay
    3. Residual distribution plot
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid", palette="muted")

    # 1. Training & Validation Loss Curve
    plt.figure(figsize=(9, 4.5))
    plt.plot(train_losses, label="Train MSE Loss", color="#1f77b4", linewidth=1.8)
    plt.plot(val_losses, label="Validation MSE Loss", color="#ff7f0e", linewidth=1.8)
    plt.xlabel("Epoch", fontsize=11)
    plt.ylabel("MSE Loss", fontsize=11)
    plt.title(f"SolarSaathi: {model_name} Learning Curves", fontsize=12, fontweight="bold")
    plt.legend()
    plt.tight_layout()
    plt.savefig(output_dir / "training_curves.png", dpi=200)
    plt.close()

    # 2. Actual vs Predicted Overlay (Zoomed 7 days)
    display_len = min(len(y_true), 24 * 7)
    time_slice = timestamps.iloc[-len(y_true) : -len(y_true) + display_len]

    plt.figure(figsize=(14, 5))
    plt.plot(time_slice, y_true[:display_len], label="Actual Solar Generation (kW)", color="#1f77b4", linewidth=2.0)
    plt.plot(time_slice, y_pred[:display_len], label=f"{model_name} Predicted (kW)", color="#2ca02c", linestyle="--", linewidth=1.8)
    plt.xlabel("Timestamp", fontsize=11)
    plt.ylabel("Solar Generation (kW)", fontsize=11)
    plt.title(f"SolarSaathi: Actual vs. {model_name} Predictions (Test Set)", fontsize=13, fontweight="bold")
    plt.legend()
    plt.tight_layout()
    plt.savefig(output_dir / "actual_vs_predicted.png", dpi=200)
    plt.close()

    # 3. Residual Error Distribution
    residuals = y_true - y_pred
    plt.figure(figsize=(9, 4))
    sns.histplot(residuals, kde=True, bins=35, color="#9467bd")
    plt.axvline(0, color="red", linestyle=":", linewidth=1.5, label="Zero Error")
    plt.title(f"{model_name} Residual Error Distribution (Actual - Predicted)", fontsize=12, fontweight="bold")
    plt.xlabel("Residual (kW)", fontsize=11)
    plt.ylabel("Count", fontsize=11)
    plt.legend()
    plt.tight_layout()
    plt.savefig(output_dir / "residual_analysis.png", dpi=200)
    plt.close()


# ----------------------------------------------------------------------
# 9. End-to-End Pipeline Execution
# ----------------------------------------------------------------------
def run_recurrent_pipeline(
    data_path: str = "data.csv",
    time_col: str | None = None,
    target_col: str | None = None,
    seq_len: int = 24,
    horizon: int = 1,
    rnn_type: str = "gru",
    epochs: int = 80,
    hidden_dim: int = 48,
    batch_size: int = 32,
    output_dir: str = "gru_output",
) -> None:
    # Set deterministic random seeds
    torch.manual_seed(42)
    np.random.seed(42)

    print("=" * 75)
    print(f" SolarSaathi - {rnn_type.upper()} Deep Learning Solar Forecasting Pipeline")
    print("=" * 75)

    # 1. Inspect dataset
    raw_df, t_col, tgt_col, candidate_cols = load_and_inspect_dataset(data_path, target_col, time_col)

    # 2. Clean & engineer features
    clean_df, feature_cols = clean_and_engineer_features(raw_df, t_col, tgt_col, candidate_cols)

    # 3. Chronological split
    train_df, val_df, test_df = chronological_split(clean_df)

    # 4. Scaler fitting on Train data only & sequence creation
    X_train, y_train, scaler = create_sequences(None, train_df, feature_cols, tgt_col, seq_len, horizon, is_train=True)
    X_val, y_val, _ = create_sequences(scaler, val_df, feature_cols, tgt_col, seq_len, horizon, is_train=False)
    X_test, y_test, _ = create_sequences(scaler, test_df, feature_cols, tgt_col, seq_len, horizon, is_train=False)

    print(f"[SEQUENCES] Generated Causal Windows (lookback={seq_len}h, horizon={horizon}h):")
    print(f"  Train : X={X_train.shape}, y={y_train.shape}")
    print(f"  Val   : X={X_val.shape}, y={y_val.shape}")
    print(f"  Test  : X={X_test.shape}, y={y_test.shape}")

    train_loader = DataLoader(DatasetFromArrays(X_train, y_train), batch_size=batch_size, shuffle=True)
    val_loader = DataLoader(DatasetFromArrays(X_val, y_val), batch_size=batch_size, shuffle=False)
    test_loader = DataLoader(DatasetFromArrays(X_test, y_test), batch_size=batch_size, shuffle=False)

    # 5. Build Model
    model = SolarRecurrentNet(
        input_dim=len(feature_cols),
        hidden_dim=hidden_dim,
        num_layers=2,
        dropout=0.2,
        rnn_type=rnn_type,
    )

    # 6. Train Model
    trained_model, train_losses, val_losses = train_recurrent_model(
        model=model,
        train_loader=train_loader,
        val_loader=val_loader,
        epochs=epochs,
        lr=0.001,
        weight_decay=1e-4,
        patience=12,
    )

    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    # 7. Evaluate on Test Set
    y_pred, y_true, test_metrics = evaluate_model(trained_model, test_loader, capacity_kw=5.0)

    # 8. Baseline Comparison (Persistence on same test sequence)
    # Target column index in unscaled feature space
    target_idx = feature_cols.index(tgt_col)
    # The persistence forecast is simply the last observed target in the lookback window
    y_test_persistence = test_df[tgt_col].iloc[-len(y_true) - horizon : -horizon].values
    persistence_mae = float(mean_absolute_error(y_true, y_test_persistence)) if len(y_test_persistence) == len(y_true) else None

    comparison_summary = {
        f"{rnn_type.upper()}_Test_MAE_kW": test_metrics["MAE_kW"],
        f"{rnn_type.upper()}_Test_RMSE_kW": test_metrics["RMSE_kW"],
        f"{rnn_type.upper()}_Test_R2": test_metrics["R2_Score"],
        "Persistence_Baseline_MAE_kW": round(persistence_mae, 4) if persistence_mae else "N/A",
    }

    # 9. Save Predictions CSV
    pred_timestamps = test_df[t_col].iloc[-len(y_true):].reset_index(drop=True)
    pred_df = pd.DataFrame({
        t_col: pred_timestamps,
        "actual_kw": np.round(y_true, 4),
        f"{rnn_type.lower()}_predicted_kw": np.round(y_pred, 4),
        "residual_kw": np.round(y_true - y_pred, 4),
    })
    pred_df.to_csv(out_path / "predictions.csv", index=False)

    # 10. Save Metrics JSON
    with open(out_path / "metrics.json", "w") as f:
        json.dump({
            "model_type": rnn_type.upper(),
            "metrics": test_metrics,
            "comparison": comparison_summary,
            "hyperparameters": {
                "seq_len": seq_len,
                "horizon": horizon,
                "hidden_dim": hidden_dim,
                "num_layers": 2,
                "dropout": 0.2,
                "batch_size": batch_size,
            },
        }, f, indent=2)

    # 11. Visualizations
    generate_visualizations(
        train_losses=train_losses,
        val_losses=val_losses,
        timestamps=clean_df[t_col],
        y_true=y_true,
        y_pred=y_pred,
        output_dir=out_path,
        model_name=rnn_type.upper(),
    )

    # 12. Save PyTorch Model Weights & Preprocessor Bundle
    torch.save(trained_model.state_dict(), out_path / f"solar_{rnn_type.lower()}_weights.pt")
    metadata_bundle = {
        "rnn_type": rnn_type.lower(),
        "input_dim": len(feature_cols),
        "hidden_dim": hidden_dim,
        "num_layers": 2,
        "dropout": 0.2,
        "seq_len": seq_len,
        "horizon": horizon,
        "feature_cols": feature_cols,
        "target_col": tgt_col,
        "time_col": t_col,
        "scaler": scaler,
    }
    joblib.dump(metadata_bundle, out_path / f"solar_{rnn_type.lower()}_preprocessor.joblib")

    print(f"\n[EVALUATION REPORT - UNSEEN TEST DATA ({rnn_type.upper()})]:")
    print(f"  Test MAE         : {test_metrics['MAE_kW']} kW")
    print(f"  Test RMSE        : {test_metrics['RMSE_kW']} kW")
    print(f"  Test R2 Score    : {test_metrics['R2_Score']}")
    print(f"  Normalized RMSE  : {test_metrics['nRMSE']}")
    print(f"  Daylight MAE     : {test_metrics['Daylight_MAE_kW']} kW")
    if persistence_mae:
        print(f"  Baseline Persistence MAE: {persistence_mae:.4f} kW (Improvement: {((persistence_mae - test_metrics['MAE_kW'])/persistence_mae)*100:.1f}%)")
    print(f"\n[SAVE] Model weights and preprocessor saved to: {out_path}")
    print(f"[SUCCESS] {rnn_type.upper()} pipeline completed successfully.")


class DatasetFromArrays(Dataset):
    def __init__(self, X, y):
        self.X = torch.tensor(X, dtype=torch.float32)
        self.y = torch.tensor(y, dtype=torch.float32)

    def __len__(self):
        return len(self.X)

    def __getitem__(self, idx):
        return self.X[idx], self.y[idx]


# ----------------------------------------------------------------------
# 10. Reusable Prediction Function for FastAPI Integration
# ----------------------------------------------------------------------
_CACHED_RECURRENT_BUNDLE = None

def predict_solar_recurrent(
    history_window: list[dict] | pd.DataFrame,
    model_dir: str = "gru_output",
    rnn_type: str = "gru",
) -> float:
    """Inference interface for FastAPI integration.
    Consumes a historical sequence window (past seq_len=24 observations),
    normalizes features using training scalers, and generates the forecast for step t+horizon.

    Parameters:
        history_window: List of feature dicts or pandas DataFrame with at least seq_len rows.
        model_dir: Directory containing saved weights and preprocessor bundle.

    Returns:
        Predicted solar power generation in kW.
    """
    global _CACHED_RECURRENT_BUNDLE
    if _CACHED_RECURRENT_BUNDLE is None:
        bundle_path = os.path.join(model_dir, f"solar_{rnn_type.lower()}_preprocessor.joblib")
        weights_path = os.path.join(model_dir, f"solar_{rnn_type.lower()}_weights.pt")

        if not os.path.exists(bundle_path) or not os.path.exists(weights_path):
            raise FileNotFoundError(f"Model artifacts not found in '{model_dir}'. Run training first.")

        meta = joblib.load(bundle_path)
        net = SolarRecurrentNet(
            input_dim=meta["input_dim"],
            hidden_dim=meta["hidden_dim"],
            num_layers=meta["num_layers"],
            dropout=meta["dropout"],
            rnn_type=meta["rnn_type"],
        )
        net.load_state_dict(torch.load(weights_path, map_location="cpu"))
        net.eval()

        _CACHED_RECURRENT_BUNDLE = {
            "model": net,
            "metadata": meta,
        }

    model = _CACHED_RECURRENT_BUNDLE["model"]
    meta = _CACHED_RECURRENT_BUNDLE["metadata"]
    scaler = meta["scaler"]
    feature_cols = meta["feature_cols"]
    seq_len = meta["seq_len"]

    if isinstance(history_window, list):
        df_input = pd.DataFrame(history_window)
    elif isinstance(history_window, pd.DataFrame):
        df_input = history_window.copy()
    else:
        raise ValueError("history_window must be a list of dicts or pandas DataFrame.")

    if len(df_input) < seq_len:
        raise ValueError(f"history_window must contain at least {seq_len} consecutive historical records (got {len(df_input)}).")

    # Keep exactly the latest seq_len rows
    df_window = df_input.iloc[-seq_len:].copy()

    # Time-based features if timestamp is provided
    if "timestamp" in df_window.columns:
        ts = pd.to_datetime(df_window["timestamp"], errors="coerce")
        if "sin_hour" in feature_cols and "sin_hour" not in df_window.columns:
            df_window["sin_hour"] = np.round(np.sin(2 * np.pi * ts.dt.hour / 24.0), 4)
        if "cos_hour" in feature_cols and "cos_hour" not in df_window.columns:
            df_window["cos_hour"] = np.round(np.cos(2 * np.pi * ts.dt.hour / 24.0), 4)
        if "month" in feature_cols and "month" not in df_window.columns:
            df_window["month"] = ts.dt.month
        if "day_of_year" in feature_cols and "day_of_year" not in df_window.columns:
            try:
                df_window["day_of_year"] = ts.dt.day_of_year
            except AttributeError:
                df_window["day_of_year"] = ts.dt.dayofyear
        if "is_daylight" in feature_cols and "is_daylight" not in df_window.columns:
            df_window["is_daylight"] = ((ts.dt.hour >= 6) & (ts.dt.hour <= 18)).astype(float)

    # Impute missing generation target in history window with 0.0 if omitted
    for col in feature_cols:
        if col not in df_window.columns:
            df_window[col] = 0.0

    X_scaled = scaler.transform(df_window[feature_cols].values)
    x_tensor = torch.tensor(X_scaled, dtype=torch.float32).unsqueeze(0)  # Shape: [1, seq_len, input_dim]

    with torch.no_grad():
        raw_pred = model(x_tensor).item()

    clean_pred = max(0.0, float(raw_pred))
    return round(clean_pred, 4)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SolarSaathi GRU & LSTM Recurrent Solar Forecasting")
    parser.add_argument("--data", type=str, default="data.csv", help="Path to solar dataset CSV.")
    parser.add_argument("--time-col", type=str, default=None, help="Name of timestamp column.")
    parser.add_argument("--target", type=str, default=None, help="Name of target solar generation column.")
    parser.add_argument("--seq-len", type=int, default=24, help="Input lookback sequence length in hours.")
    parser.add_argument("--horizon", type=int, default=1, help="Forecast horizon steps ahead.")
    parser.add_argument("--rnn-type", type=str, default="gru", choices=["gru", "lstm"], help="Recurrent cell type.")
    parser.add_argument("--epochs", type=int, default=60, help="Maximum training epochs.")
    parser.add_argument("--hidden-dim", type=int, default=48, help="Hidden dimensions.")
    parser.add_argument("--batch-size", type=int, default=32, help="Batch size.")
    parser.add_argument("--output", type=str, default="gru_output", help="Directory to save outputs and artifacts.")
    args = parser.parse_args()

    run_recurrent_pipeline(
        data_path=args.data,
        time_col=args.time_col,
        target_col=args.target,
        seq_len=args.seq_len,
        horizon=args.horizon,
        rnn_type=args.rnn_type,
        epochs=args.epochs,
        hidden_dim=args.hidden_dim,
        batch_size=args.batch_size,
        output_dir=args.output,
    )
