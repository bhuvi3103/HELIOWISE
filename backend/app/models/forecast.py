"""SQLAlchemy Model for Solar Generation Forecasts & Uncertainty Bounds"""

from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Index, func
from backend.app.core.database import Base


class ForecastRecord(Base):
    __tablename__ = "forecast_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    installation_id = Column(String(50), ForeignKey("installations.installation_id"), nullable=False, index=True)
    forecast_generated_at = Column(DateTime, server_default=func.now(), index=True)
    target_timestamp = Column(DateTime, nullable=False, index=True)
    forecast_kw = Column(Float, nullable=False)
    lower_bound_p10_kw = Column(Float, nullable=True)
    upper_bound_p90_kw = Column(Float, nullable=True)
    model_version = Column(String(50), default="XGBoost+Conformal_v1")

    __table_args__ = (
        Index("idx_inst_target", "installation_id", "target_timestamp"),
    )
