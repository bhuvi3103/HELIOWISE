"""HelioWise API - Solar Digital Twin & Simulation Scenarios"""

from typing import List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.models.installation import Installation
from backend.app.models.digital_twin import DigitalTwinSimulation
from backend.app.services.simulation_service import SimulationEngine
from backend.app.schemas.intelligence_upgrade import SimulationRequest

router = APIRouter(prefix="/simulations", tags=["Digital Twin"])


@router.post("")
def run_and_save_simulation(payload: SimulationRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Calculates diurnal generation under simulated hardware & environmental variables."""
    inst = db.query(Installation).filter(Installation.installation_id == payload.installation_id).first()
    if not inst:
        raise HTTPException(status_code=404, detail=f"Installation '{payload.installation_id}' not found")

    result = SimulationEngine.simulate_scenario(
        installation=inst,
        capacity_kw=payload.capacity_kw,
        efficiency_pct=payload.efficiency_pct,
        degradation_pct=payload.degradation_pct,
        soiling_loss_pct=payload.soiling_loss_pct,
        shading_loss_pct=payload.shading_loss_pct,
        temp_coefficient_pct=payload.temp_coefficient_pct,
        battery_capacity_kwh=payload.battery_capacity_kwh,
    )

    if payload.save_scenario:
        record = DigitalTwinSimulation(
            installation_id=payload.installation_id,
            scenario_name=payload.scenario_name,
            capacity_kw=payload.capacity_kw,
            efficiency_pct=payload.efficiency_pct,
            degradation_pct=payload.degradation_pct,
            soiling_loss_pct=payload.soiling_loss_pct,
            shading_loss_pct=payload.shading_loss_pct,
            temp_coefficient_pct=payload.temp_coefficient_pct,
            battery_capacity_kwh=payload.battery_capacity_kwh,
            baseline_generation_kwh=result["baseline_generation_kwh"],
            simulated_generation_kwh=result["simulated_generation_kwh"],
            energy_delta_kwh=result["energy_delta_kwh"],
            percent_change=result["percent_change"],
            financial_delta=result["financial_delta_daily"],
        )
        saved = SimulationEngine.save_simulation(db, record)
        result["simulation_id"] = saved.id

    return result


@router.get("/{installation_id}")
def get_simulation_history(installation_id: str, limit: int = 10, db: Session = Depends(get_db)):
    """Retrieves saved simulation history for the specified installation."""
    sims = SimulationEngine.list_simulations(db, installation_id, limit=limit)
    return [
        {
            "id": s.id,
            "scenario_name": s.scenario_name,
            "capacity_kw": s.capacity_kw,
            "efficiency_pct": s.efficiency_pct,
            "baseline_kwh": s.baseline_generation_kwh,
            "simulated_kwh": s.simulated_generation_kwh,
            "energy_delta_kwh": s.energy_delta_kwh,
            "percent_change": s.percent_change,
            "financial_delta_daily": s.financial_delta,
            "created_at": s.created_at.isoformat() if s.created_at else "",
        }
        for s in sims
    ]
