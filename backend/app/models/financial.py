"""SQLAlchemy Model for Financial Intelligence Configuration & Projections"""

from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, func
from backend.app.core.database import Base


class FinancialSettings(Base):
    __tablename__ = "financial_settings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    installation_id = Column(String(50), ForeignKey("installations.installation_id"), unique=True, nullable=False, index=True)
    electricity_tariff_per_kwh = Column(Float, default=7.50, nullable=False)  # Base grid import rate (INR)
    feed_in_tariff_per_kwh = Column(Float, default=4.00, nullable=False)      # Solar export rate (INR)
    currency = Column(String(10), default="INR", nullable=False)
    installation_cost = Column(Float, default=250000.0, nullable=False)        # Capex
    annual_om_cost = Column(Float, default=5000.0, nullable=False)            # Operations & Maintenance
    grid_escalation_rate_pct = Column(Float, default=3.0, nullable=False)      # Annual grid price inflation %
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
