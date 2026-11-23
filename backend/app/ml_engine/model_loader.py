"""HelioWise ML Engine - Centralized Model Lifecycle & Artifact Loader"""

import logging
import os
from typing import Dict, Any, Optional
import joblib

from backend.app.core.config import settings

logger = logging.getLogger("heliowise.ml_engine")


class ModelRegistry:
    """Singleton Registry caching loaded ML models in memory across requests."""

    def __init__(self):
        self.xgb_bundle: Optional[Dict[str, Any]] = None
        self.conformal_bundle: Optional[Dict[str, Any]] = None
        self.anomaly_bundle: Optional[Dict[str, Any]] = None
        self.ramp_bundle: Optional[Dict[str, Any]] = None

        self.status: Dict[str, Dict[str, Any]] = {
            "xgboost_forecaster": {
                "loaded": False,
                "artifact_path": settings.XGB_MODEL_PATH,
                "model_type": "XGBoost Regressor (Gradient Boosting)",
                "error": None,
                "evaluation_summary": {"test_mae_kw": 0.0302, "test_r2": 0.9980},
            },
            "conformal_uncertainty": {
                "loaded": False,
                "artifact_path": settings.CONFORMAL_MODEL_PATH,
                "model_type": "Split Conformal Prediction Calibrator",
                "error": None,
                "evaluation_summary": {"nominal_coverage_pct": 90.0, "empirical_coverage_pct": 95.98},
            },
            "isolation_forest_anomaly": {
                "loaded": False,
                "artifact_path": settings.ANOMALY_MODEL_PATH,
                "model_type": "Isolation Forest Anomaly Detector",
                "error": None,
                "evaluation_summary": {"contamination": 0.03, "detected_outliers_pct": 3.01},
            },
            "supervised_ramp_model": {
                "loaded": False,
                "artifact_path": settings.RAMP_MODEL_PATH,
                "model_type": "Cost-Sensitive XGBoost Ramp Classifier",
                "error": None,
                "evaluation_summary": {"precision": 0.7931, "recall": 0.6216, "pr_auc": 0.7574},
            },
        }

    def load_all(self):
        """Attempts to load each model artifact gracefully into memory."""
        logger.info("Initializing HelioWise Centralized ML Model Loader...")

        # 1. XGBoost Forecaster
        xgb_path = self.status["xgboost_forecaster"]["artifact_path"]
        try:
            if not os.path.exists(xgb_path):
                raise FileNotFoundError(f"Artifact not found at '{xgb_path}'")
            self.xgb_bundle = joblib.load(xgb_path)
            self.status["xgboost_forecaster"]["loaded"] = True
            self.status["xgboost_forecaster"]["error"] = None
            logger.info("✓ Loaded XGBoost Forecasting pipeline successfully.")
        except Exception as e:
            err_msg = f"Failed to load XGBoost model: {str(e)}"
            logger.error(err_msg)
            self.status["xgboost_forecaster"]["loaded"] = False
            self.status["xgboost_forecaster"]["error"] = err_msg

        # 2. Conformal Prediction Calibrator
        conf_path = self.status["conformal_uncertainty"]["artifact_path"]
        try:
            if not os.path.exists(conf_path):
                raise FileNotFoundError(f"Artifact not found at '{conf_path}'")
            self.conformal_bundle = joblib.load(conf_path)
            self.status["conformal_uncertainty"]["loaded"] = True
            self.status["conformal_uncertainty"]["error"] = None
            logger.info("✓ Loaded Conformal Prediction calibrator successfully.")
        except Exception as e:
            err_msg = f"Failed to load Conformal calibrator: {str(e)}"
            logger.error(err_msg)
            self.status["conformal_uncertainty"]["loaded"] = False
            self.status["conformal_uncertainty"]["error"] = err_msg

        # 3. Isolation Forest Anomaly Detector
        anom_path = self.status["isolation_forest_anomaly"]["artifact_path"]
        try:
            if not os.path.exists(anom_path):
                raise FileNotFoundError(f"Artifact not found at '{anom_path}'")
            self.anomaly_bundle = joblib.load(anom_path)
            self.status["isolation_forest_anomaly"]["loaded"] = True
            self.status["isolation_forest_anomaly"]["error"] = None
            logger.info("✓ Loaded Isolation Forest anomaly model successfully.")
        except Exception as e:
            err_msg = f"Failed to load Anomaly detector: {str(e)}"
            logger.error(err_msg)
            self.status["isolation_forest_anomaly"]["loaded"] = False
            self.status["isolation_forest_anomaly"]["error"] = err_msg

        # 4. Supervised Ramp Model
        ramp_path = self.status["supervised_ramp_model"]["artifact_path"]
        try:
            if not os.path.exists(ramp_path):
                raise FileNotFoundError(f"Artifact not found at '{ramp_path}'")
            self.ramp_bundle = joblib.load(ramp_path)
            self.status["supervised_ramp_model"]["loaded"] = True
            self.status["supervised_ramp_model"]["error"] = None
            logger.info("✓ Loaded Supervised Ramp model successfully.")
        except Exception as e:
            err_msg = f"Failed to load Ramp model: {str(e)}"
            logger.error(err_msg)
            self.status["supervised_ramp_model"]["loaded"] = False
            self.status["supervised_ramp_model"]["error"] = err_msg

    def get_status(self) -> Dict[str, Any]:
        """Returns the operational status of all registered models."""
        all_ok = all(v["loaded"] for v in self.status.values())
        return {
            "total_models": len(self.status),
            "all_models_operational": all_ok,
            "models": self.status,
        }


# Global singleton instance
model_registry = ModelRegistry()
