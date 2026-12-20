"""Application configuration loaded from environment variables."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent


@dataclass(frozen=True)
class Settings:
    app_name: str = "APS Power RMS & IMS"
    app_version: str = "1.0.0"
    app_env: str = os.getenv("APP_ENV", "development")
    database_url: str = os.getenv(
        "DATABASE_URL",
        f"sqlite:///{(BASE_DIR / 'aps_power_local.db').as_posix()}",
    )
    cors_origins: str = os.getenv(
        "CORS_ORIGINS", "http://localhost:3000,http://localhost:8000,http://127.0.0.1:8000"
    )

    # Auth / RBAC (keep false for zero-friction local demo; set true in production!)
    auth_enforced: bool = os.getenv("AUTH_ENFORCED", "false").lower() == "true"
    secret_key: str = os.getenv("SECRET_KEY", "dev-only-aps-power-change-in-production")

    # Ooorja Rush (https://rush.ooorja.com/) — Resonant Electronics
    ooorja_base_url: str = os.getenv("OOORJA_BASE_URL", "https://rush.ooorja.com")
    ooorja_api_key: str = os.getenv("OOORJA_API_KEY", "")
    ooorja_api_token: str = os.getenv("OOORJA_API_TOKEN", "")
    ooorja_timeout_seconds: int = int(os.getenv("OOORJA_TIMEOUT_SECONDS", "20"))

    # Business rules / Analytics thresholds
    fsn_fast_days: int = int(os.getenv("FSN_FAST_DAYS", "90"))
    fsn_slow_days: int = int(os.getenv("FSN_SLOW_DAYS", "180"))
    fsn_non_moving_days: int = int(os.getenv("FSN_NON_MOVING_DAYS", "365"))
    fsn_fast_min_qty: float = float(os.getenv("FSN_FAST_MIN_QTY", "5"))
    po_over_receipt_tolerance_pct: float = float(
        os.getenv("PO_OVER_RECEIPT_TOLERANCE_PCT", "0")
    )
    transit_aging_alert_days: int = int(os.getenv("TRANSIT_AGING_ALERT_DAYS", "7"))


settings = Settings()
