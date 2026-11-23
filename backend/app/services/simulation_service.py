"""HelioWise Service - Solar Digital Twin & Simulation Engine
===========================================================
Simulates solar PV plant generation under varied hardware, environmental,
and operational parameters against baseline physical configurations.
"""

import math
from typing import Dict, Any, List
from sqlalchemy.orm import Session

from backend.app.models.installation import Installation
from backend.app.models.digital_twin import DigitalTwinSimulation


class SimulationEngine:
    """Physics-informed parametric solar PV simulator."""

    @staticmethod
    def simulate_scenario(
        installation: Installation,
        capacity_kw: float,
        efficiency_pct: float,
        degradation_pct: float = 0.0,
        soiling_loss_pct: float = 3.0,
        shading_loss_pct: float = 2.0,
        temp_coefficient_pct: float = -0.38,
        battery_capacity_kwh: float = 0.0,
        ambient_temp_avg_c: float = 30.0,
        tariff_per_kwh: float = 7.50,
    ) -> Dict[str, Any]:
        """Calculates 24-hour diurnal generation curves for baseline and simulated parameters."""
        base_cap = installation.capacity_kw
        base_eff = installation.module_efficiency * 100.0 if installation.module_efficiency <= 1.0 else installation.module_efficiency
        base_losses = installation.system_loss_fraction * 100.0 if installation.system_loss_fraction <= 1.0 else installation.system_loss_fraction

        # Standard thermal loss model: P_loss = temp_coeff * (T_cell - 25)
        # T_cell approx = T_ambient + (NOCT - 20) * (G / 800)
        temp_delta = max(0.0, ambient_temp_avg_c - 25.0)
        thermal_derate = 1.0 + (temp_coefficient_pct / 100.0) * temp_delta

        total_sim_derate = (
            (1.0 - (degradation_pct / 100.0))
            * (1.0 - (soiling_loss_pct / 100.0))
            * (1.0 - (shading_loss_pct / 100.0))
            * thermal_derate
        )

        base_derate = (1.0 - (base_losses / 100.0)) * (1.0 + (-0.38 / 100.0) * temp_delta)

        hourly_comparison = []
        total_baseline_kwh = 0.0
        total_simulated_kwh = 0.0

        for hour in range(24):
            # Diurnal bell curve (sunrise 06:00, peak 12:30, sunset 18:30)
            if 6 <= hour <= 18:
                solar_factor = math.sin(math.pi * (hour - 6) / 12.0) ** 1.3
            else:
                solar_factor = 0.0

            # Baseline generation (kW)
            base_kw = round(base_cap * solar_factor * base_derate * (base_eff / 20.0), 2)
            # Simulated generation (kW)
            sim_kw = round(capacity_kw * solar_factor * total_sim_derate * (efficiency_pct / 20.0), 2)

            total_baseline_kwh += base_kw
            total_simulated_kwh += sim_kw

            hourly_comparison.append({
                "hour": f"{hour:02d}:00",
                "baseline_kw": base_kw,
                "simulated_kw": sim_kw,
                "delta_kw": round(sim_kw - base_kw, 2),
            })

        total_baseline_kwh = round(total_baseline_kwh, 2)
        total_simulated_kwh = round(total_simulated_kwh, 2)
        delta_kwh = round(total_simulated_kwh - total_baseline_kwh, 2)
        pct_change = round(((total_simulated_kwh - total_baseline_kwh) / max(total_baseline_kwh, 0.01)) * 100.0, 2)
        financial_delta = round(delta_kwh * tariff_per_kwh, 2)

        # Battery utilization estimation (if storage attached)
        surplus_captured_kwh = 0.0
        if battery_capacity_kwh > 0:
            surplus_captured_kwh = min(battery_capacity_kwh * 0.9, max(0.0, total_simulated_kwh * 0.35))

        return {
            "baseline_generation_kwh": total_baseline_kwh,
            "simulated_generation_kwh": total_simulated_kwh,
            "energy_delta_kwh": delta_kwh,
            "percent_change": pct_change,
            "financial_delta_daily": financial_delta,
            "financial_delta_monthly": round(financial_delta * 30, 2),
            "financial_delta_annual": round(financial_delta * 365, 2),
            "battery_surplus_captured_kwh": round(surplus_captured_kwh, 2),
            "hourly_curve": hourly_comparison,
            "parameters": {
                "capacity_kw": capacity_kw,
                "efficiency_pct": efficiency_pct,
                "degradation_pct": degradation_pct,
                "soiling_loss_pct": soiling_loss_pct,
                "shading_loss_pct": shading_loss_pct,
                "temp_coefficient_pct": temp_coefficient_pct,
                "battery_capacity_kwh": battery_capacity_kwh,
            },
        }

    @staticmethod
    def save_simulation(db: Session, record: DigitalTwinSimulation) -> DigitalTwinSimulation:
        db.add(record)
        db.commit()
        db.refresh(record)
        return record

    @staticmethod
    def list_simulations(db: Session, installation_id: str, limit: int = 10) -> List[DigitalTwinSimulation]:
        return (
            db.query(DigitalTwinSimulation)
            .filter(DigitalTwinSimulation.installation_id == installation_id)
            .order_by(DigitalTwinSimulation.created_at.desc())
            .limit(limit)
            .all()
        )
