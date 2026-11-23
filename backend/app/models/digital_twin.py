"""SQLAlchemy Model for Solar Digital Twin Scenarios & Simulations"""

from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Index, func
from backend.app.core.database import Base


class DigitalTwinSimulation(Base):
    __tablename__ = "digital_twin_simulations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    installation_id = Column(String(50), ForeignKey("installations.installation_id"), nullable=False, index=True)
    scenario_name = Column(String(100), nullable=False)
    capacity_kw = Column(Float, nullable=False)
    efficiency_pct = Column(Float, nullable=False)
    degradation_pct = Column(Float, default=0.0)
    soiling_loss_pct = Column(Float, default=3.0)
    shading_loss_pct = Column(Float, default=2.0)
    temp_coefficient_pct = Column(Float, default=-0.38)
    battery_capacity_kwh = Column(Float, default=0.0)
    baseline_generation_kwh = Column(Float, nullable=False)
    simulated_generation_kwh = Column(Float, nullable=False)
    energy_delta_kwh = Column(Float, nullable=False)
    percent_change = Column(Float, nullable=False)
    financial_delta = Column(Float, nullable=False)
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (
        Index("idx_sim_inst_created", "installation_id", "created_at"),
    )
