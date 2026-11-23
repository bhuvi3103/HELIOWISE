"""HelioWise API - AI Fault Diagnosis & Anomaly Intelligence"""

from typing import List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.models.installation import Installation
from backend.app.models.alert import OperationalAlert
from backend.app.services.anomaly_service import AnomalyIntelligenceService

router = APIRouter(prefix="/anomalies", tags=["Fault & Anomaly Intelligence"])


@router.get("")
def list_all_anomalies(limit: int = 50, db: Session = Depends(get_db)) -> List[Dict[str, Any]]:
    """Returns recent anomaly events across all installations."""
    alerts = (
        db.query(OperationalAlert)
        .order_by(OperationalAlert.timestamp.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": a.id,
            "installation_id": a.installation_id,
            "alert_type": a.alert_type,
            "severity": a.severity,
            "timestamp": a.timestamp.isoformat() if a.timestamp else "",
            "score_or_prob": a.score_or_prob,
            "description": a.description,
            "acknowledged": a.acknowledged,
            "diagnosis": AnomalyIntelligenceService.diagnose_root_causes(a),
        }
        for a in alerts
    ]


@router.get("/{installation_id}")
def get_installation_anomalies(installation_id: str, limit: int = 25, db: Session = Depends(get_db)):
    """Retrieves diagnosed anomaly events for a specific installation."""
    inst = db.query(Installation).filter(Installation.installation_id == installation_id).first()
    if not inst:
        raise HTTPException(status_code=404, detail=f"Installation '{installation_id}' not found")

    return AnomalyIntelligenceService.list_anomalies(db, installation_id, limit=limit)


@router.get("/{installation_id}/health")
def get_plant_health_score(installation_id: str, db: Session = Depends(get_db)):
    """Computes a 0-100 deterministic plant health score and breakdown."""
    inst = db.query(Installation).filter(Installation.installation_id == installation_id).first()
    if not inst:
        raise HTTPException(status_code=404, detail=f"Installation '{installation_id}' not found")

    return AnomalyIntelligenceService.get_plant_health(db, inst)
