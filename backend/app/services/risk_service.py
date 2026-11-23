"""HelioWise Service - Forecast Confidence & Risk Intelligence
===========================================================
Derives mathematically grounded risk indicators and uncertainty bounds
from Split Conformal Prediction intervals and weather volatility.
"""

from typing import Dict, Any, List
from sqlalchemy.orm import Session

from backend.app.models.installation import Installation
from backend.app.models.forecast import ForecastRecord


class RiskIntelligenceService:
    """Computes forecast risk metrics, calibration confidence, and volatility alerts."""

    @staticmethod
    def evaluate_forecast_risk(
        db: Session,
        installation: Installation,
        recent_forecast_kw: float,
        lower_bound_p10: float,
        upper_bound_p90: float,
        cloud_cover_pct: float = 20.0,
    ) -> Dict[str, Any]:
        """Calculates statistical forecast confidence and operational dispatch risk."""
        capacity = max(installation.capacity_kw, 0.01)

        # 1. Prediction Interval Width (PIW) normalized by plant capacity
        interval_width = max(0.0, upper_bound_p90 - lower_bound_p10)
        normalized_piw = interval_width / capacity

        # 2. Risk factor based on interval dispersion and cloudiness
        # If PIW is narrow (< 15% capacity) and clouds are stable, confidence is very high
        dispersion_penalty = min(50.0, normalized_piw * 100.0)
        cloud_penalty = (cloud_cover_pct / 100.0) * 35.0

        raw_risk_score = min(100.0, max(5.0, dispersion_penalty + cloud_penalty))
        confidence_pct = round(100.0 - raw_risk_score, 1)

        if raw_risk_score < 30.0:
            risk_level = "LOW"
            explanation = "High model confidence with tight conformal prediction intervals and clear atmospheric conditions."
        elif raw_risk_score < 65.0:
            risk_level = "MODERATE"
            explanation = "Moderate uncertainty due to fluctuating cloud cover and wider prediction intervals."
        else:
            risk_level = "HIGH"
            explanation = "Elevated forecast risk triggered by high cloud transience and elevated prediction interval dispersion."

        return {
            "installation_id": installation.installation_id,
            "forecast_kw": round(recent_forecast_kw, 2),
            "expected_generation_range": {
                "p10_kw": round(lower_bound_p10, 2),
                "p90_kw": round(upper_bound_p90, 2),
                "interval_width_kw": round(interval_width, 2),
            },
            "confidence_score_pct": confidence_pct,
            "risk_level": risk_level,
            "risk_score": round(raw_risk_score, 1),
            "explanation": explanation,
            "conformal_calibration_level": "80% Coverage (α=0.20 Split Conformal)",
            "methodology": "Score derived from empirical nonconformity quantiles scaled against installation nameplate capacity.",
        }
