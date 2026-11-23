"""HelioWise Unified Backend - Database Connection & Session Management"""

import logging
from typing import Generator
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker, Session

from backend.app.core.config import settings

logger = logging.getLogger("heliowise.database")

# Handle SQLite specific parameters
connect_args = {}
if settings.DATABASE_URL.startswith("sqlite"):
    connect_args = {"check_same_thread": False}

try:
    engine = create_engine(
        settings.DATABASE_URL,
        connect_args=connect_args,
        pool_pre_ping=True,
    )
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    logger.info(f"Database engine initialized with URI: {settings.DATABASE_URL.split('@')[-1]}")
except Exception as e:
    logger.error(f"Failed to initialize database engine: {e}")
    # Fallback to local SQLite if PostgreSQL URI is provided but database server is offline
    fallback_uri = "sqlite:///./heliowise_fallback.db"
    logger.warning(f"Falling back to local SQLite engine: {fallback_uri}")
    engine = create_engine(fallback_uri, connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db() -> Generator[Session, None, None]:
    """FastAPI Dependency providing a transactional database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Creates database tables if they do not already exist and seeds installations."""
    try:
        import os
        import pandas as pd
        import backend.app.models  # noqa: F401
        from backend.app.models.installation import Installation

        Base.metadata.create_all(bind=engine)
        logger.info("Database tables verified/created successfully.")

        # Seed installations on startup if empty
        db = SessionLocal()
        try:
            count = db.query(Installation).count()
            if count == 0 and os.path.exists(settings.INSTALLATIONS_CSV_PATH):
                df = pd.read_csv(settings.INSTALLATIONS_CSV_PATH)
                for _, row in df.iterrows():
                    inst = Installation(
                        installation_id=row["installation_id"],
                        location_key=row["location_key"],
                        location_name=row["location_name"],
                        state=row["state"],
                        latitude=float(row["latitude"]),
                        longitude=float(row["longitude"]),
                        elevation_m=float(row["elevation_m"]),
                        capacity_kw=float(row["capacity_kw"]),
                        tilt_deg=float(row["tilt_deg"]),
                        azimuth_deg=float(row["azimuth_deg"]),
                        module_type=row["module_type"],
                        module_efficiency=float(row["module_efficiency"]),
                        inverter_capacity_kva=float(row["inverter_capacity_kva"]),
                        inverter_efficiency=float(row["inverter_efficiency"]),
                        system_loss_fraction=float(row["system_loss_fraction"]),
                        tracking_type=row.get("tracking_type", "Fixed"),
                        commissioning_date=str(row.get("commissioning_date", "")),
                    )
                    db.add(inst)
                db.commit()
                logger.info(f"Seeded {len(df)} verified installations on startup.")

            # Seed default operator account if no users exist
            from backend.app.models.user import User
            from backend.app.core.security import hash_password
            user_count = db.query(User).count()
            if user_count == 0:
                demo_user = User(
                    email="operator@heliowise.com",
                    full_name="Solar Fleet Operator",
                    hashed_password=hash_password("heliowise123"),
                    phone="+91 98765 43210",
                    role="operator",
                    primary_installation_id="INST_PUD_001",
                )
                db.add(demo_user)
                db.commit()
                logger.info("Seeded default operator account (operator@heliowise.com).")
        finally:
            db.close()
    except Exception as e:
        logger.error(f"Error during database table creation/seeding: {e}")
