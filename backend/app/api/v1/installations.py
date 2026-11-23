"""HelioWise API v1 - Solar Installations Management & Multi-Plant Map"""

import logging
import os
import pandas as pd
from typing import List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.core.database import get_db
from backend.app.models.installation import Installation
from backend.app.schemas.installation import InstallationResponse, InstallationListResponse
from backend.app.schemas.intelligence_upgrade import InstallationCreateRequest
from backend.app.services.anomaly_service import AnomalyIntelligenceService

logger = logging.getLogger("heliowise.api.installations")
router = APIRouter(prefix="/installations", tags=["Installations"])


def seed_installations_if_empty(db: Session):
    """Loads and seeds verified installation records from pilot_installations.csv."""
    count = db.query(Installation).count()
    if count == 0 and os.path.exists(settings.INSTALLATIONS_CSV_PATH):
        try:
            df = pd.read_csv(settings.INSTALLATIONS_CSV_PATH)
            for _, row in df.iterrows():
                inst = Installation(
                    installation_id=row["installation_id"],
                    location_key=row["location_key"],
                    location_name=row["location_name"],
                    state=row["state"],
                    latitude=float(row["latitude"]),
                    longitude=float(row["longitude"]),
                    elevation_m=float(row["elevation_m"]),
                    capacity_kw=float(row["capacity_kw"]),
                    tilt_deg=float(row["tilt_deg"]),
                    azimuth_deg=float(row["azimuth_deg"]),
                    module_type=row["module_type"],
                    module_efficiency=float(row["module_efficiency"]),
                    inverter_capacity_kva=float(row["inverter_capacity_kva"]),
                    inverter_efficiency=float(row["inverter_efficiency"]),
                    system_loss_fraction=float(row["system_loss_fraction"]),
                    tracking_type=row.get("tracking_type", "Fixed"),
                    commissioning_date=str(row.get("commissioning_date", "")),
                )
                db.add(inst)
            db.commit()
            logger.info(f"Seeded {len(df)} verified installations from {settings.INSTALLATIONS_CSV_PATH}")
        except Exception as e:
            db.rollback()
            logger.error(f"Failed to seed installations: {e}")


@router.get("", response_model=InstallationListResponse)
def list_installations(db: Session = Depends(get_db)):
    """Retrieves all registered rooftop solar installations."""
    seed_installations_if_empty(db)
    records = db.query(Installation).all()
    return InstallationListResponse(
        total=len(records),
        installations=[InstallationResponse.model_validate(r) for r in records],
    )


@router.get("/map-summary")
def get_map_summary(db: Session = Depends(get_db)) -> List[Dict[str, Any]]:
    """Retrieves multi-plant geographical coordinates, operational health, and capacity overview."""
    seed_installations_if_empty(db)
    records = db.query(Installation).all()
    summaries = []
    for r in records:
        health_info = AnomalyIntelligenceService.get_plant_health(db, r)
        summaries.append({
            "installation_id": r.installation_id,
            "name": r.location_name,
            "state": r.state,
            "latitude": r.latitude,
            "longitude": r.longitude,
            "capacity_kw": r.capacity_kw,
            "health_score": health_info["health_score"],
            "status": health_info["status"],
            "active_alerts": health_info["active_alerts_count"],
            "module_type": r.module_type,
            "tilt_deg": r.tilt_deg,
        })
    return summaries


@router.get("/{installation_id}", response_model=InstallationResponse)
def get_installation(installation_id: str, db: Session = Depends(get_db)):
    """Retrieves technical specification metadata for a specific solar installation."""
    seed_installations_if_empty(db)
    inst = db.query(Installation).filter(Installation.installation_id == installation_id).first()
    if not inst:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Installation '{installation_id}' not found in HelioWise registry.",
        )
    return InstallationResponse.model_validate(inst)


@router.post("", response_model=InstallationResponse, status_code=status.HTTP_201_CREATED)
def create_installation(payload: InstallationCreateRequest, db: Session = Depends(get_db)):
    """Registers a new solar PV installation into the HelioWise platform."""
    existing = db.query(Installation).filter(Installation.installation_id == payload.installation_id).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Installation '{payload.installation_id}' already exists.",
        )

    inst = Installation(**payload.model_dump())
    db.add(inst)
    db.commit()
    db.refresh(inst)
    return InstallationResponse.model_validate(inst)


@router.put("/{installation_id}", response_model=InstallationResponse)
def update_installation(installation_id: str, payload: InstallationCreateRequest, db: Session = Depends(get_db)):
    """Updates technical specification metadata for a solar installation."""
    inst = db.query(Installation).filter(Installation.installation_id == installation_id).first()
    if not inst:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Installation '{installation_id}' not found.",
        )

    for field, value in payload.model_dump().items():
        setattr(inst, field, value)

    db.commit()
    db.refresh(inst)
    return InstallationResponse.model_validate(inst)


@router.delete("/{installation_id}")
def delete_installation(installation_id: str, db: Session = Depends(get_db)):
    """Deletes an installation from the registry."""
    inst = db.query(Installation).filter(Installation.installation_id == installation_id).first()
    if not inst:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Installation '{installation_id}' not found.",
        )

    db.delete(inst)
    db.commit()
    return {"status": "success", "message": f"Installation '{installation_id}' deleted."}
