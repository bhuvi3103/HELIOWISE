"""SQLAlchemy Model for Battery Storage System Configuration & Optimization"""

from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, func
from backend.app.core.database import Base


class BatterySystemConfig(Base):
    __tablename__ = "battery_system_configs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    installation_id = Column(String(50), ForeignKey("installations.installation_id"), unique=True, nullable=False, index=True)
    capacity_kwh = Column(Float, default=10.0, nullable=False)
    max_charge_power_kw = Column(Float, default=3.3, nullable=False)
    max_discharge_power_kw = Column(Float, default=3.3, nullable=False)
    charge_efficiency_pct = Column(Float, default=92.0, nullable=False)
    discharge_efficiency_pct = Column(Float, default=92.0, nullable=False)
    min_soc_pct = Column(Float, default=15.0, nullable=False)
    max_soc_pct = Column(Float, default=95.0, nullable=False)
    current_soc_pct = Column(Float, default=68.0, nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
