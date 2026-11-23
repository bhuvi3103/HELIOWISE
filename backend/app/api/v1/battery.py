"""HelioWise API - Battery Storage Optimization & Dispatch"""

from typing import Dict, Any
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.models.installation import Installation
from backend.app.services.battery_service import BatteryService
from backend.app.schemas.intelligence_upgrade import BatteryConfigRequest, BatteryOptimizationRequest

router = APIRouter(prefix="/battery", tags=["Battery Optimization"])


@router.get("/{installation_id}")
def get_battery_optimization(installation_id: str, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Retrieves current battery telemetry, charging/discharging schedules, and peak-shaving savings."""
    inst = db.query(Installation).filter(Installation.installation_id == installation_id).first()
    if not inst:
        raise HTTPException(status_code=404, detail=f"Installation '{installation_id}' not found")

    return BatteryService.simulate_dispatch(db, inst)


@router.post("/configuration")
def update_battery_config(payload: BatteryConfigRequest, db: Session = Depends(get_db)):
    """Configures battery capacity, power ratings, and depth of discharge limits."""
    inst = db.query(Installation).filter(Installation.installation_id == payload.installation_id).first()
    if not inst:
        raise HTTPException(status_code=404, detail=f"Installation '{payload.installation_id}' not found")

    cfg = BatteryService.update_config(
        db=db,
        installation_id=payload.installation_id,
        capacity_kwh=payload.capacity_kwh,
        max_charge_power_kw=payload.max_charge_power_kw,
        max_discharge_power_kw=payload.max_discharge_power_kw,
        min_soc_pct=payload.min_soc_pct,
        max_soc_pct=payload.max_soc_pct,
    )
    return {
        "status": "success",
        "installation_id": cfg.installation_id,
        "capacity_kwh": cfg.capacity_kwh,
        "max_charge_power_kw": cfg.max_charge_power_kw,
        "max_discharge_power_kw": cfg.max_discharge_power_kw,
        "min_soc_pct": cfg.min_soc_pct,
        "max_soc_pct": cfg.max_soc_pct,
        "current_soc_pct": cfg.current_soc_pct,
    }


@router.post("/optimization")
def run_custom_optimization(payload: BatteryOptimizationRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Runs a simulated dispatch schedule with transient user parameters."""
    inst = db.query(Installation).filter(Installation.installation_id == payload.installation_id).first()
    if not inst:
        raise HTTPException(status_code=404, detail=f"Installation '{payload.installation_id}' not found")

    return BatteryService.simulate_dispatch(
        db=db,
        installation=inst,
        custom_capacity_kwh=payload.custom_capacity_kwh,
        custom_min_soc=payload.custom_min_soc,
        custom_max_soc=payload.custom_max_soc,
    )
