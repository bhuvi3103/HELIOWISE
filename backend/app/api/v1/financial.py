"""HelioWise API - Solar Financial Intelligence & ROI Engine"""

from typing import Dict, Any
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.models.installation import Installation
from backend.app.services.financial_service import FinancialService
from backend.app.schemas.intelligence_upgrade import FinancialConfigRequest

router = APIRouter(prefix="/financial", tags=["Financial Intelligence"])


@router.get("/{installation_id}")
def get_financial_summary(installation_id: str, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Retrieves energy cost savings, feed-in revenues, payback period, and monetized loss impact."""
    inst = db.query(Installation).filter(Installation.installation_id == installation_id).first()
    if not inst:
        raise HTTPException(status_code=404, detail=f"Installation '{installation_id}' not found")

    return FinancialService.calculate_financials(db, inst)


@router.post("/configuration")
def update_financial_configuration(payload: FinancialConfigRequest, db: Session = Depends(get_db)):
    """Updates user-configured electricity tariffs, capex, and O&M assumptions."""
    inst = db.query(Installation).filter(Installation.installation_id == payload.installation_id).first()
    if not inst:
        raise HTTPException(status_code=404, detail=f"Installation '{payload.installation_id}' not found")

    updated = FinancialService.update_settings(
        db=db,
        installation_id=payload.installation_id,
        tariff=payload.electricity_tariff_per_kwh,
        feed_in_tariff=payload.feed_in_tariff_per_kwh,
        capex=payload.installation_cost,
        om_cost=payload.annual_om_cost,
        currency=payload.currency,
    )
    return {
        "status": "success",
        "installation_id": updated.installation_id,
        "electricity_tariff_per_kwh": updated.electricity_tariff_per_kwh,
        "feed_in_tariff_per_kwh": updated.feed_in_tariff_per_kwh,
        "installation_cost": updated.installation_cost,
        "annual_om_cost": updated.annual_om_cost,
        "currency": updated.currency,
    }
