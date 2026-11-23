"""HelioWise Service - Solar Financial Intelligence
=================================================
Calculates energy cost offsets, grid tariff ROI, payback periods,
and monetizes loss impact from anomalies.
"""

from typing import Dict, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import func

from backend.app.models.installation import Installation
from backend.app.models.financial import FinancialSettings
from backend.app.models.telemetry import TelemetryObservation
from backend.app.models.alert import OperationalAlert


class FinancialService:
    """Computes financial yields, savings, loss monetization, and capital payback."""

    @staticmethod
    def get_or_create_settings(db: Session, installation_id: str) -> FinancialSettings:
        settings = (
            db.query(FinancialSettings)
            .filter(FinancialSettings.installation_id == installation_id)
            .first()
        )
        if not settings:
            settings = FinancialSettings(
                installation_id=installation_id,
                electricity_tariff_per_kwh=7.50,
                feed_in_tariff_per_kwh=4.00,
                currency="INR",
                installation_cost=250000.0,
                annual_om_cost=5000.0,
                grid_escalation_rate_pct=3.0,
            )
            db.add(settings)
            db.commit()
            db.refresh(settings)
        return settings

    @staticmethod
    def calculate_financials(db: Session, installation: Installation) -> Dict[str, Any]:
        settings = FinancialService.get_or_create_settings(db, installation.installation_id)

        # Calculate today's / recent generation sum
        recent_telemetry = (
            db.query(func.sum(TelemetryObservation.generation_kw))
            .filter(TelemetryObservation.installation_id == installation.installation_id)
            .scalar()
        ) or 0.0

        # Estimate typical daily generation based on capacity if telemetry sparse (approx 4.5 peak sun hours)
        daily_kwh = round(float(recent_telemetry) if recent_telemetry > 0 else (installation.capacity_kw * 4.4), 2)
        monthly_kwh = round(daily_kwh * 30.0, 2)
        annual_kwh = round(daily_kwh * 365.0, 2)

        # Tariff calculations
        daily_savings = round(daily_kwh * settings.electricity_tariff_per_kwh, 2)
        monthly_savings = round(monthly_kwh * settings.electricity_tariff_per_kwh, 2)
        annual_savings = round(annual_kwh * settings.electricity_tariff_per_kwh, 2)
        net_annual_savings = round(annual_savings - settings.annual_om_cost, 2)

        # ROI & Payback period (Simple Payback: Capex / Net Annual Savings)
        simple_payback_years = (
            round(settings.installation_cost / max(net_annual_savings, 1.0), 1)
            if net_annual_savings > 0
            else 99.0
        )
        twenty_five_year_roi_pct = round(
            ((net_annual_savings * 25.0 - settings.installation_cost) / max(settings.installation_cost, 1.0)) * 100.0,
            1,
        )

        # Monetize anomaly losses: count recent alerts and compute lost kWh
        alert_count = (
            db.query(OperationalAlert)
            .filter(
                OperationalAlert.installation_id == installation.installation_id,
                OperationalAlert.severity.in_(["HIGH", "MEDIUM"]),
            )
            .count()
        )
        estimated_lost_kwh = round(alert_count * (installation.capacity_kw * 0.8), 2)
        financial_loss_incurred = round(estimated_lost_kwh * settings.electricity_tariff_per_kwh, 2)

        # Self consumption and grid offset
        self_consumption_pct = 78.5  # Typical commercial/residential solar offset
        grid_dependency_pct = round(100.0 - self_consumption_pct, 1)

        # Monthly breakdown projection
        monthly_chart = [
            {"month": m, "savings": round(monthly_savings * factor, 1), "yield_kwh": round(monthly_kwh * factor, 1)}
            for m, factor in [
                ("Jan", 0.92), ("Feb", 1.05), ("Mar", 1.18), ("Apr", 1.25),
                ("May", 1.22), ("Jun", 0.98), ("Jul", 0.90), ("Aug", 0.94),
                ("Sep", 1.02), ("Oct", 0.95), ("Nov", 0.88), ("Dec", 0.85)
            ]
        ]

        return {
            "installation_id": installation.installation_id,
            "currency": settings.currency,
            "tariff_per_kwh": settings.electricity_tariff_per_kwh,
            "feed_in_tariff_per_kwh": settings.feed_in_tariff_per_kwh,
            "daily_savings": daily_savings,
            "monthly_savings": monthly_savings,
            "annual_savings": annual_savings,
            "net_annual_savings": net_annual_savings,
            "installation_cost": settings.installation_cost,
            "simple_payback_years": simple_payback_years,
            "twenty_five_year_roi_pct": twenty_five_year_roi_pct,
            "self_consumption_pct": self_consumption_pct,
            "grid_dependency_pct": grid_dependency_pct,
            "estimated_lost_kwh": estimated_lost_kwh,
            "financial_loss_incurred": financial_loss_incurred,
            "monthly_breakdown": monthly_chart,
            "assumptions": {
                "annual_om_cost": settings.annual_om_cost,
                "escalation_rate_pct": settings.grid_escalation_rate_pct,
                "estimated_peak_sun_hours": 4.4,
            },
        }

    @staticmethod
    def update_settings(
        db: Session,
        installation_id: str,
        tariff: Optional[float] = None,
        feed_in_tariff: Optional[float] = None,
        capex: Optional[float] = None,
        om_cost: Optional[float] = None,
        currency: Optional[str] = None,
    ) -> FinancialSettings:
        settings = FinancialService.get_or_create_settings(db, installation_id)
        if tariff is not None:
            settings.electricity_tariff_per_kwh = tariff
        if feed_in_tariff is not None:
            settings.feed_in_tariff_per_kwh = feed_in_tariff
        if capex is not None:
            settings.installation_cost = capex
        if om_cost is not None:
            settings.annual_om_cost = om_cost
        if currency is not None:
            settings.currency = currency
        db.commit()
        db.refresh(settings)
        return settings
