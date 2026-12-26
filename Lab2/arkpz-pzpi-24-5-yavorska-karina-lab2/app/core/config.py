"""Application settings read from environment variables."""

import os
from dataclasses import dataclass
from functools import lru_cache


def _env_int(name: str, default: int) -> int:
    """Read an integer environment variable, falling back to ``default``."""
    raw = os.getenv(name)
    return int(raw) if raw else default


def _env_float(name: str, default: float) -> float:
    """Read a float environment variable, falling back to ``default``."""
    raw = os.getenv(name)
    return float(raw) if raw else default


@dataclass(frozen=True)
class Settings:
    """All tunable parameters of the server in one immutable object."""

    app_name: str
    mongo_uri: str
    db_name: str
    api_prefix: str
    default_locale: str
    session_hours: int
    min_tank_level_percent: float
    level_max_age_minutes: int
    telemetry_batch_limit: int
    packet_ttl_days: int


@lru_cache
def get_settings() -> Settings:
    """Build settings once per process (environment is read on first call)."""
    return Settings(
        app_name=os.getenv("AQUAZONE_APP_NAME", "AquaZone Irrigation Control API"),
        mongo_uri=os.getenv("AQUAZONE_MONGO_URI", "mongodb://localhost:27017"),
        db_name=os.getenv("AQUAZONE_DB_NAME", "aquazone"),
        api_prefix="/api/v1",
        default_locale=os.getenv("AQUAZONE_DEFAULT_LOCALE", "uk"),
        session_hours=_env_int("AQUAZONE_SESSION_HOURS", 12),
        min_tank_level_percent=_env_float("AQUAZONE_MIN_TANK_LEVEL", 20.0),
        level_max_age_minutes=_env_int("AQUAZONE_LEVEL_MAX_AGE_MIN", 60),
        telemetry_batch_limit=_env_int("AQUAZONE_TELEMETRY_BATCH_LIMIT", 500),
        packet_ttl_days=_env_int("AQUAZONE_PACKET_TTL_DAYS", 7),
    )
