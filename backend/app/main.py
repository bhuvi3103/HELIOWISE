"""HelioWise - Unified FastAPI Backend Main Application
=====================================================
Centralized orchestrator coordinating:
- Solar PV Installation Registry (Puducherry & Chennai)
- XGBoost Generation Forecasting Pipeline
- Split Conformal Prediction Uncertainty Quantification
- Isolation Forest Operational Outlier Detection
- Supervised Down-Ramp Early Warning System
"""

import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.core.config import settings
from backend.app.core.database import init_db
from backend.app.ml_engine.model_loader import model_registry
from backend.app.schemas.intelligence import ModelsStatusResponse

from backend.app.api.v1.installations import router as installations_router
from backend.app.api.v1.forecast import router as forecast_router
from backend.app.api.v1.intelligence import router as intelligence_router
from backend.app.api.v1.weather import router as weather_router
from backend.app.api.v1.simulations import router as simulations_router
from backend.app.api.v1.financial import router as financial_router
from backend.app.api.v1.battery import router as battery_router
from backend.app.api.v1.assistant import router as assistant_router
from backend.app.api.v1.anomalies import router as anomalies_router
from backend.app.api.v1.auth import router as auth_router

# Configure structured logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("heliowise.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application Lifespan: Loads database schemas and ML models once at startup."""
    logger.info("Starting HelioWise Unified Backend...")
    # 1. Initialize database tables
    init_db()
    # 2. Centralized model loading
    model_registry.load_all()
    yield
    logger.info("Shutting down HelioWise Unified Backend...")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Unified API Gateway coordinating ML forecasting, uncertainty bounds, and operational risk for HelioWise",
    lifespan=lifespan,
)

# CORS Middleware Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register v1 Routers
app.include_router(auth_router, prefix="/api/v1")
app.include_router(installations_router, prefix="/api/v1")
app.include_router(forecast_router, prefix="/api/v1")
app.include_router(intelligence_router, prefix="/api/v1")
app.include_router(weather_router, prefix="/api/v1")
app.include_router(simulations_router, prefix="/api/v1")
app.include_router(financial_router, prefix="/api/v1")
app.include_router(battery_router, prefix="/api/v1")
app.include_router(assistant_router, prefix="/api/v1")
app.include_router(anomalies_router, prefix="/api/v1")


@app.get("/api/v1/health", tags=["System"])
def health_check():
    """System liveness probe returning API version and status."""
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.APP_ENV,
    }


@app.get("/api/v1/models/status", response_model=ModelsStatusResponse, tags=["System"])
def get_models_status():
    """Inspects the operational availability and loaded status of all primary ML models."""
    return model_registry.get_status()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.app.main:app", host=settings.HOST, port=settings.PORT, reload=settings.DEBUG)
