#!/usr/bin/env python3
"""SolarSaathi - FastAPI Service for Solar Change Point Detection
================================================================
Exposes REST endpoints for:
1. /changepoint/detect/offline : Batch retrospective change point detection using PELT.
2. /changepoint/stream/update  : Real-time causal streaming change detection using Online CUSUM.
"""

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
import pandas as pd
import numpy as np

from solar_changepoint.detect_changepoints import (
    detect_solar_changepoints_offline,
    OnlineCUSUMDetector,
    prepare_solar_metrics_for_cpd,
    asdict,
)

app = FastAPI(
    title="SolarSaathi Change Point Detection API",
    description="Microservice providing PELT and Sequential CUSUM change-point detection for rooftop solar systems",
    version="1.0.0",
)


# In-memory streaming CUSUM state store per system_id (for demonstration)
STREAM_DETECTORS: Dict[str, OnlineCUSUMDetector] = {}


class DailyTelemetryRecord(BaseModel):
    date: str = Field(..., description="Date (YYYY-MM-DD)")
    daily_energy_kwh: float = Field(..., description="Total solar energy generation for the day (kWh)", ge=0.0)
    daily_pr: Optional[float] = Field(None, description="Performance ratio proxy (if available)", ge=0.0)
    daily_peak_kw: Optional[float] = Field(None, description="Peak generation during the day (kW)", ge=0.0)


class OfflineBatchRequest(BaseModel):
    records: List[DailyTelemetryRecord]
    min_segment_days: int = Field(5, description="Minimum duration in days for a segment", ge=2)
    penalty_multiplier: float = Field(2.0, description="BIC penalty multiplier", ge=0.5)


class ChangePointResponse(BaseModel):
    event_id: int
    timestamp: str
    pre_segment_start: str
    pre_segment_end: str
    post_segment_start: str
    post_segment_end: str
    pre_mean: float
    post_mean: float
    delta_mean: float
    pct_change: float
    shift_direction: str
    p_value: float
    cohen_d: float
    event_type: str
    duration_days: float
    description: str


class OfflineDetectionResponse(BaseModel):
    total_days: int
    detected_change_points: int
    events: List[ChangePointResponse]
    caveat: str = (
        "Statistical change-point detected; isolates operational pattern shifts but does not independently "
        "diagnose specific hardware faults without physical inspection."
    )


class StreamInitRequest(BaseModel):
    system_id: str = Field("default_system", description="Rooftop solar system identifier")
    target_mean: float = Field(..., description="Calibrated baseline mean (mu_0)")
    target_std: float = Field(..., description="Calibrated baseline standard deviation (sigma_0)", gt=0.0)
    slack_ratio: float = Field(0.5, description="Slack parameter k = slack_ratio * sigma_0")
    threshold_ratio: float = Field(4.0, description="Decision threshold h = threshold_ratio * sigma_0")


class StreamTelemetryPoint(BaseModel):
    system_id: str = Field("default_system", description="Rooftop solar system identifier")
    timestamp: str = Field(..., description="Observation timestamp or date string")
    value: float = Field(..., description="Observed generation metric (e.g. daily PR or daily kWh)")


class StreamAlertResponse(BaseModel):
    system_id: str
    index: int
    timestamp: Optional[str]
    value: float
    s_pos: float
    s_neg: float
    threshold: float
    alert: Optional[str]
    interpretation: str


@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "SolarSaathi Change Point Detection"}


@app.post("/changepoint/detect/offline", response_model=OfflineDetectionResponse)
def detect_offline(request: OfflineBatchRequest):
    """Executes retrospective PELT change-point detection on a sequence of daily solar records."""
    if len(request.records) < 2 * request.min_segment_days:
        raise HTTPException(
            status_code=400,
            detail=f"At least {2 * request.min_segment_days} daily records required for analysis."
        )

    df = pd.DataFrame([r.dict() for r in request.records])
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values(by="date").reset_index(drop=True)

    metric_col = "daily_pr" if df["daily_pr"].notna().all() else "daily_energy_kwh"

    cp_indices, events = detect_solar_changepoints_offline(
        daily_df=df,
        metric_col=metric_col,
        min_segment_days=request.min_segment_days,
        penalty_multiplier=request.penalty_multiplier,
    )

    events_payload = [asdict(e) for e in events]
    return OfflineDetectionResponse(
        total_days=len(df),
        detected_change_points=len(events),
        events=events_payload,
    )


@app.post("/changepoint/stream/init")
def init_stream_detector(req: StreamInitRequest):
    """Calibrates in-control baseline for online sequential CUSUM monitoring."""
    detector = OnlineCUSUMDetector(
        target_mean=req.target_mean,
        target_std=req.target_std,
        slack_ratio=req.slack_ratio,
        threshold_ratio=req.threshold_ratio,
    )
    STREAM_DETECTORS[req.system_id] = detector
    return {
        "status": "initialized",
        "system_id": req.system_id,
        "mu_0": req.target_mean,
        "sigma_0": req.target_std,
        "k": detector.k,
        "h": detector.h,
    }


@app.post("/changepoint/stream/update", response_model=StreamAlertResponse)
def stream_update(point: StreamTelemetryPoint):
    """Processes a single real-time telemetry observation using online CUSUM without lookahead."""
    detector = STREAM_DETECTORS.get(point.system_id)
    if not detector:
        # Auto-initialize with default conservative baseline if not explicitly initialized
        detector = OnlineCUSUMDetector(target_mean=point.value, target_std=0.1, slack_ratio=0.5, threshold_ratio=4.0)
        STREAM_DETECTORS[point.system_id] = detector

    result = detector.update(x=point.value, timestamp=point.timestamp)

    if result["alert"] == "DOWNWARD_SHIFT":
        interp = "Alert: Sustained downward change in generation detected by sequential CUSUM."
    elif result["alert"] == "UPWARD_SHIFT":
        interp = "Alert: Sustained upward change in generation detected by sequential CUSUM."
    else:
        interp = "Telemetry remains within calibrated statistical control limits."

    return StreamAlertResponse(
        system_id=point.system_id,
        index=result["index"],
        timestamp=result["timestamp"],
        value=result["value"],
        s_pos=result["s_pos"],
        s_neg=result["s_neg"],
        threshold=result["threshold"],
        alert=result["alert"],
        interpretation=interp,
    )
