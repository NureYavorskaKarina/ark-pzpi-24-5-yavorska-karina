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


def _env_bool(name: str, default: bool) -> bool:
    """Read a boolean environment variable: 1, true, yes, on mean ``True``."""
    raw = os.getenv(name)
    return raw.strip().lower() in ("1", "true", "yes", "on") if raw else default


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
    data_dir: str
    scheduler_enabled: bool
    scheduler_interval_seconds: int
    audit_ttl_days: int
    llm_api_key: str
    llm_model: str
    llm_url: str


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
        data_dir=os.getenv("AQUAZONE_DATA_DIR", "var"),
        scheduler_enabled=_env_bool("AQUAZONE_SCHEDULER", True),
        scheduler_interval_seconds=_env_int("AQUAZONE_SCHEDULER_INTERVAL", 60),
        audit_ttl_days=_env_int("AQUAZONE_AUDIT_TTL_DAYS", 365),
        llm_api_key=os.getenv("AQUAZONE_LLM_API_KEY", ""),
        llm_model=os.getenv("AQUAZONE_LLM_MODEL", "claude-haiku-5-5"),
        llm_url=os.getenv("AQUAZONE_LLM_URL", "https://api.anthropic.com/v1/messages"),
    )
