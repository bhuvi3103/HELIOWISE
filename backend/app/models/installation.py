"""SQLAlchemy Model for Solar PV Installations"""

from sqlalchemy import Column, String, Float, Integer, Date, DateTime, func
from backend.app.core.database import Base


class Installation(Base):
    __tablename__ = "installations"

    installation_id = Column(String(50), primary_key=True, index=True)
    location_key = Column(String(50), nullable=False)
    location_name = Column(String(100), nullable=False)
    state = Column(String(50), nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    elevation_m = Column(Float, nullable=False)
    capacity_kw = Column(Float, nullable=False)
    tilt_deg = Column(Float, nullable=False)
    azimuth_deg = Column(Float, nullable=False)
    module_type = Column(String(50), nullable=False)
    module_efficiency = Column(Float, nullable=False)
    inverter_capacity_kva = Column(Float, nullable=False)
    inverter_efficiency = Column(Float, nullable=False)
    system_loss_fraction = Column(Float, nullable=False)
    tracking_type = Column(String(20), default="Fixed")
    commissioning_date = Column(String(20), nullable=True)
    created_at = Column(DateTime, server_default=func.now())
