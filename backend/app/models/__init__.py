"""HelioWise Models Registry"""

from backend.app.models.installation import Installation
from backend.app.models.telemetry import TelemetryObservation
from backend.app.models.forecast import ForecastRecord
from backend.app.models.alert import OperationalAlert
from backend.app.models.digital_twin import DigitalTwinSimulation
from backend.app.models.financial import FinancialSettings
from backend.app.models.battery import BatterySystemConfig
from backend.app.models.assistant import AIChatMessage
from backend.app.models.user import User

__all__ = [
    "Installation",
    "TelemetryObservation",
    "ForecastRecord",
    "OperationalAlert",
    "DigitalTwinSimulation",
    "FinancialSettings",
    "BatterySystemConfig",
    "AIChatMessage",
    "User",
]
