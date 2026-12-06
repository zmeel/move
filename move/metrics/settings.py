"""The analysis settings from the settings screen, with the SPEC defaults when never changed."""

from dataclasses import asdict, replace

from sqlalchemy import select
from sqlalchemy.orm import Session

from move.analysis.speed_model import CyclingModel
from move.analysis.workout_intensity import (
    ZONES_ON_HR_MAX,
    ZONES_ON_KARVONEN,
    AnalysisSettings,
    ZoneModel,
)
from move.config import get_settings
from move.db.models import Account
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


def zone_model_json(zones: ZoneModel) -> dict:
    """A zone model as stored: method and the six limits in percent."""
    return {"method": zones.method, "limits_pct": list(zones.limits_pct)}


def own_zone_model(account: Account | None) -> ZoneModel | None:
    """The account's own zone model, or None when it uses the default one."""
    return zone_model_from(account.zone_model) if account and account.zone_model else None


def zone_model_for_account(session: Session, account_id: int) -> ZoneModel:
    """The zones of an account: its own, else the default from the settings screen."""
    own = own_zone_model(session.get(Account, account_id))
    return own or load_analysis_settings(session).zones


def zone_models_of_accounts(
    session: Session, account_ids: frozenset[int] | None
) -> list[ZoneModel]:
    """The distinct zone models of these accounts (None: all accounts), in account order."""
    if account_ids is None:
        account_ids = frozenset(session.scalars(select(Account.id)))
    models = [zone_model_for_account(session, account_id) for account_id in sorted(account_ids)]
    return list(dict.fromkeys(models))


def settings_for_account(
    session: Session, settings: AnalysisSettings, account_id: int
) -> AnalysisSettings:
    """The analysis settings with the zones of one account (the cycling model is shared)."""
    own = own_zone_model(session.get(Account, account_id))
    return replace(settings, zones=own) if own else settings


def load_analysis_settings(session: Session) -> AnalysisSettings:
    """The default zone model and the cycling model as currently set."""
    zones = zone_model_from(read_setting(session, ZONES_KEY))
    return AnalysisSettings(zones, cycling_model_from(read_setting(session, CYCLING_KEY)))


def save_analysis_settings(session: Session, settings: AnalysisSettings) -> None:
    """Store the zone model and the cycling model."""
    write_setting(session, ZONES_KEY, zone_model_json(settings.zones))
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
