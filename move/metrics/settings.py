"""The analysis settings from the settings screen, with the SPEC defaults when never changed."""

from dataclasses import asdict

from sqlalchemy.orm import Session

from move.analysis.speed_model import CyclingModel
from move.analysis.workout_intensity import (
    ZONES_ON_HR_MAX,
    ZONES_ON_KARVONEN,
    AnalysisSettings,
    ZoneModel,
)
from move.config import get_settings
from move.db.queries.app_settings import read_setting, write_setting

ZONES_KEY = "zone_model"
CYCLING_KEY = "cycling_model"
SYNC_KEY = "sync"
ZONE_METHODS = (ZONES_ON_HR_MAX, ZONES_ON_KARVONEN)
ZONE_LIMIT_COUNT = 6


def zone_model_from(value: dict | None) -> ZoneModel:
    """A zone model from stored JSON; anything invalid gives the default (50-100 % HRmax)."""
    if not value or value.get("method") not in ZONE_METHODS:
        return ZoneModel()
    limits = tuple(float(limit) for limit in value.get("limits_pct", ()))
    if len(limits) != ZONE_LIMIT_COUNT or list(limits) != sorted(set(limits)):
        return ZoneModel(method=value["method"])
    return ZoneModel(method=value["method"], limits_pct=limits)


def cycling_model_from(value: dict | None) -> CyclingModel:
    """The cycling model from stored JSON, with the SPEC defaults for missing values."""
    defaults = asdict(CyclingModel())
    stored = {key: float(number) for key, number in (value or {}).items() if key in defaults}
    return CyclingModel(**{**defaults, **stored})


def load_analysis_settings(session: Session) -> AnalysisSettings:
    """Zone model and cycling model as currently set."""
    zones = zone_model_from(read_setting(session, ZONES_KEY))
    return AnalysisSettings(zones, cycling_model_from(read_setting(session, CYCLING_KEY)))


def save_analysis_settings(session: Session, settings: AnalysisSettings) -> None:
    """Store the zone model and the cycling model."""
    zones = {"method": settings.zones.method, "limits_pct": list(settings.zones.limits_pct)}
    write_setting(session, ZONES_KEY, zones)
    write_setting(session, CYCLING_KEY, asdict(settings.cycling))


def sync_interval_minutes(session: Session) -> int:
    """The interval set on the settings screen, else MOVE_SYNC_INTERVAL_MINUTES."""
    stored = read_setting(session, SYNC_KEY) or {}
    interval = stored.get("interval_minutes")
    return (
        interval
        if isinstance(interval, int) and interval > 0
        else get_settings().sync_interval_minutes
    )


def save_sync_interval(session: Session, minutes: int) -> None:
    """Store the synchronisation interval in minutes."""
    write_setting(session, SYNC_KEY, {"interval_minutes": minutes})
