"""HelioWise API v1 - Operational Risk & Intelligence Endpoints"""

import logging
from fastapi import APIRouter, HTTPException, status

from backend.app.schemas.intelligence import (
    AnomalyTelemetryInput,
    AnomalyCheckResponse,
    RampTelemetryInput,
    RampAlertResponse,
)
from backend.app.ml_engine.anomaly_detector import run_anomaly_detection
from backend.app.ml_engine.ramp_detector import run_ramp_prediction
from backend.app.ml_engine.model_loader import model_registry

logger = logging.getLogger("heliowise.api.intelligence")
router = APIRouter(prefix="/intelligence", tags=["Intelligence & Risk"])


@router.post("/anomaly-check", response_model=AnomalyCheckResponse)
def check_anomaly(telemetry: AnomalyTelemetryInput):
    """Evaluates rooftop solar telemetry for statistical operational anomalies."""
    if not model_registry.status["isolation_forest_anomaly"]["loaded"]:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Anomaly detection model is unavailable: {model_registry.status['isolation_forest_anomaly']['error']}",
        )

    try:
        results = run_anomaly_detection(telemetry.model_dump())
        res = results[0]
        return AnomalyCheckResponse(
            is_anomaly=res["is_anomaly"],
            anomaly_score=res["anomaly_score"],
            severity=res["severity"],
            explanation=res["explanation"],
            interpretation_caveat=res["interpretation_caveat"],
        )
    except Exception as e:
        logger.error(f"Anomaly check inference error: {e}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/ramp-alert", response_model=RampAlertResponse)
def check_ramp_alert(telemetry: RampTelemetryInput):
    """Predicts impending sharp generation down-ramps (>=20% capacity drop) 1 hour in advance."""
    if not model_registry.status["supervised_ramp_model"]["loaded"]:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Ramp prediction model is unavailable: {model_registry.status['supervised_ramp_model']['error']}",
        )

    try:
        results = run_ramp_prediction(telemetry.model_dump())
        res = results[0]
        return RampAlertResponse(
            down_ramp_alert=res["down_ramp_alert"],
            down_ramp_probability=res["down_ramp_probability"],
            decision_threshold=res["decision_threshold"],
            severity=res["severity"],
            forecast_horizon_hours=res["forecast_horizon_hours"],
            warning_lead_time=res["warning_lead_time"],
            description=res["description"],
            operational_caveat=res["operational_caveat"],
        )
    except Exception as e:
        logger.error(f"Ramp prediction inference error: {e}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
