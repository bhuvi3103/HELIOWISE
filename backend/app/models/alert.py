"""SQLAlchemy Model for Operational Risk & System Anomaly Alerts"""

from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Boolean, Index, func
from backend.app.core.database import Base


class OperationalAlert(Base):
    __tablename__ = "operational_alerts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    installation_id = Column(String(50), ForeignKey("installations.installation_id"), nullable=False, index=True)
    alert_type = Column(String(50), nullable=False)  # "DOWN_RAMP_WARNING" | "ANOMALY_OUTLIER" | "CHANGE_POINT"
    severity = Column(String(20), nullable=False)    # "HIGH" | "MEDIUM" | "LOW"
    timestamp = Column(DateTime, nullable=False)
    score_or_prob = Column(Float, nullable=False)
    description = Column(String(255), nullable=False)
    acknowledged = Column(Boolean, default=False)
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (
        Index("idx_inst_alert_type", "installation_id", "alert_type"),
    )
