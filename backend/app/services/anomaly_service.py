"""HelioWise Service - Anomaly Intelligence & Plant Health Diagnosis
=================================================================
Synthesizes Isolation Forest outlier scores, Ramp down-warnings,
and telemetry deviations to compute plant health scores, classify severity,
and diagnose potential root causes.
"""

from typing import Dict, Any, List
from sqlalchemy.orm import Session
from datetime import datetime, timezone, timedelta

from backend.app.models.installation import Installation
from backend.app.models.alert import OperationalAlert
from backend.app.models.telemetry import TelemetryObservation


class AnomalyIntelligenceService:
    """Evaluates plant operational integrity, severity triage, and root cause diagnosis."""

    @staticmethod
    def get_plant_health(db: Session, installation: Installation) -> Dict[str, Any]:
        """Calculates a deterministic 0-100 plant health score based on active alerts and telemetry."""
        # Query recent alerts (last 7 days)
        cutoff = datetime.now(timezone.utc) - timedelta(days=7)
        recent_alerts = (
            db.query(OperationalAlert)
            .filter(
                OperationalAlert.installation_id == installation.installation_id,
                OperationalAlert.timestamp >= cutoff,
            )
            .all()
        )

        critical_count = sum(1 for a in recent_alerts if a.severity == "HIGH")
        medium_count = sum(1 for a in recent_alerts if a.severity == "MEDIUM")
        low_count = sum(1 for a in recent_alerts if a.severity == "LOW")

        # Base health is 100, penalized by alert severities
        penalty = (critical_count * 15.0) + (medium_count * 5.0) + (low_count * 2.0)
        health_score = max(35.0, min(100.0, round(100.0 - penalty, 1)))

        status = "Optimal"
        if health_score < 70.0:
            status = "Needs Inspection"
        elif health_score < 88.0:
            status = "Sub-Optimal"

        return {
            "installation_id": installation.installation_id,
            "health_score": health_score,
            "status": status,
            "active_alerts_count": len(recent_alerts),
            "critical_count": critical_count,
            "medium_count": medium_count,
            "low_count": low_count,
            "last_evaluated": datetime.now(timezone.utc).isoformat(),
        }

    @staticmethod
    def diagnose_root_causes(alert: OperationalAlert, weather_cloud_cover: float = 15.0) -> Dict[str, Any]:
        """Maps an anomaly event to probabilistic root causes and engineering recommendations."""
        if alert.alert_type == "DOWN_RAMP_WARNING":
            if weather_cloud_cover > 45.0:
                cause = "Rapid Cloud Passage / Weather Transience"
                prob = 0.85
                rec = "Continuous pyranometer monitoring. No physical dispatch required unless overcast persists."
                severity = "MEDIUM"
            else:
                cause = "Potential Inverter Trip or DC Circuit Breaker Disconnect"
                prob = 0.72
                rec = "Inspect main inverter logs for DC input drop or AC grid overvoltage fault."
                severity = "HIGH"
        elif alert.alert_type == "ANOMALY_OUTLIER":
            cause = "Module Soiling / Partial Shading or Mismatch"
            prob = 0.68
            rec = "Verify module cleanliness and inspect drone/ground thermography for hot spots."
            severity = "MEDIUM"
        else:
            cause = "Sensor Drift or Communications Inconsistency"
            prob = 0.55
            rec = "Recalibrate reference irradiance pyranometer and check RS485 bus integrity."
            severity = "LOW"

        return {
            "alert_id": alert.id,
            "alert_type": alert.alert_type,
            "severity": severity,
            "potential_root_cause": cause,
            "confidence_probability": prob,
            "recommended_action": rec,
            "disclaimer": "Diagnosis represents a statistical hypothesis from telemetry; not a confirmed hardware fault.",
        }

    @staticmethod
    def list_anomalies(db: Session, installation_id: str, limit: int = 20) -> List[Dict[str, Any]]:
        """Returns historical anomaly events with diagnostic intelligence."""
        alerts = (
            db.query(OperationalAlert)
            .filter(OperationalAlert.installation_id == installation_id)
            .order_by(OperationalAlert.timestamp.desc())
            .limit(limit)
            .all()
        )

        results = []
        for alert in alerts:
            diagnosis = AnomalyIntelligenceService.diagnose_root_causes(alert)
            results.append({
                "id": alert.id,
                "installation_id": alert.installation_id,
                "alert_type": alert.alert_type,
                "severity": alert.severity,
                "timestamp": alert.timestamp.isoformat() if alert.timestamp else "",
                "score_or_prob": alert.score_or_prob,
                "description": alert.description,
                "acknowledged": alert.acknowledged,
                "diagnosis": diagnosis,
            })
        return results
