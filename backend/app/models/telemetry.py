"""SQLAlchemy Model for Real-Time Solar & Weather Telemetry Observations"""

from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Index, func
from backend.app.core.database import Base


class TelemetryObservation(Base):
    __tablename__ = "telemetry_observations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    installation_id = Column(String(50), ForeignKey("installations.installation_id"), nullable=False, index=True)
    timestamp = Column(DateTime, nullable=False, index=True)
    generation_kw = Column(Float, nullable=False)
    ghi_w_m2 = Column(Float, nullable=False)
    dni_w_m2 = Column(Float, default=0.0)
    dhi_w_m2 = Column(Float, default=0.0)
    ambient_temp_c = Column(Float, nullable=False)
    module_temp_c = Column(Float, nullable=True)
    relative_humidity_pct = Column(Float, default=50.0)
    cloud_cover_pct = Column(Float, default=0.0)
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (
        Index("idx_inst_timestamp", "installation_id", "timestamp"),
    )
