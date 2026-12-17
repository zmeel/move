"""Application settings, read from environment variables (prefix MOVE_) or the .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_DATABASE_URL = "postgresql+psycopg://move:move@db:5432/move"
DEFAULT_SYNC_INTERVAL_MINUTES = 360
DEFAULT_REQUESTS_PER_SECOND = 1.0
DEFAULT_OVERPASS_URL = "https://overpass-api.de/api/interpreter"
DEFAULT_BROUTER_URL = "https://brouter.de/brouter"
DEFAULT_BROUTER_PROFILE = "trekking"
DEFAULT_NOTITIES_LOG_NOTE = "Inlogpogingen Move"
# users.username, plans.notes_updated_by and plan_waypoints.created_by are String(50)
MAX_USERNAME_LENGTH = 50


class Settings(BaseSettings):
    """All configurable values of Move. See .env.example for an explanation of each."""

    # env_ignore_empty: "MOVE_ENCRYPTION_KEY=" in .env means "not set", not an empty key.
    model_config = SettingsConfigDict(
        env_prefix="MOVE_", env_file=".env", extra="ignore", env_ignore_empty=True
    )

    database_url: str = DEFAULT_DATABASE_URL
    encryption_key: SecretStr | None = None
    admin_username: str = Field("admin", min_length=1, max_length=MAX_USERNAME_LENGTH)
    admin_password_hash: SecretStr | None = None
    secure_cookies: bool = False  # true when Move is only reached over HTTPS
    rawdata_dir: Path = Path("/data/rawdata")
    backup_dir: Path = Path("/data/backup")
    auto_restore: bool = False
    sync_interval_minutes: int = DEFAULT_SYNC_INTERVAL_MINUTES
    api_requests_per_second: float = DEFAULT_REQUESTS_PER_SECOND
    surface_lookup: bool = False  # off: routes go to an outside server only if asked for
    overpass_url: str = DEFAULT_OVERPASS_URL
    brouter_url: str = DEFAULT_BROUTER_URL  # rerouting a stretch of a plan day
    brouter_profile: str = DEFAULT_BROUTER_PROFILE
    display_timezone: str = "Europe/Amsterdam"
    notities_url: str | None = None  # Notities, which keeps a note with every login attempt
    notities_api_token: SecretStr | None = None
    notities_log_note: str = DEFAULT_NOTITIES_LOG_NOTE
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    """Return the settings, read once per process."""
    return Settings()
