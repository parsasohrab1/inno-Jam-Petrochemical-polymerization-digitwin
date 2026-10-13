"""Application configuration (12-factor style, overridable via environment)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DT_", env_file=".env", extra="ignore")

    app_name: str = "Jam Petrochemical - Process Digital Twin"
    environment: str = "development"

    # Storage
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'dt.db').as_posix()}"
    artifacts_dir: Path = BACKEND_DIR / "artifacts"

    # Simulator / real-time loop
    simulator_enabled: bool = True
    simulator_interval_s: float = 2.0
    twin_step_interval_s: float = 5.0

    # Units available in this deployment
    default_unit: str = "PP-1"

    # Model training set size (soft sensor; anomaly detector uses half).
    # Lower it for faster cold starts / CI.
    model_train_samples: int = 500

    # Prediction horizons (minutes)
    default_horizon_min: int = 60
    max_horizon_min: int = 240

    # OPC UA ingestion (shadow mode). Unset = disabled.
    ingest_opcua_endpoint: str | None = None
    ingest_period_s: float = 1.0
    ingest_security: str | None = None   # "Basic256Sha256,SignAndEncrypt,cert,key,server_cert"

    # CORS
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:4173"]

    def ensure_dirs(self) -> None:
        (BACKEND_DIR / "data").mkdir(parents=True, exist_ok=True)
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.ensure_dirs()
    return s
