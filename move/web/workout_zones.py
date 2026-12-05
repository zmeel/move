"""Time per heart rate zone for the workout page (SPEC section 8.2).

Only for workouts with heart rate for at least 80 % of the samples. HRmax comes from the
profile valid on the workout date, else from the HRmax set on the watch, else Tanaka.
"""

from dataclasses import dataclass
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from move.analysis.heart_rate_zones import (
    MIN_HEART_RATE_COVERAGE,
    sample_durations_s,
    time_in_zones_s,
    zone_limits_from_hr_max,
)
from move.analysis.hr_max import HrMax, resolve_hr_max
from move.db.models import Workout
from move.db.queries.workout_detail import birth_year_of, chart_samples, profile_valid_on

ZONE_LABELS = ("Onder zone 1", "Zone 1", "Zone 2", "Zone 3", "Zone 4", "Zone 5")
HR_MAX_SOURCE_LABELS = {
    "profile": "uit het profiel",
    "suunto": "ingesteld op het horloge",
    "tanaka": "geschat met Tanaka (208 − 0,7 × leeftijd)",
}


@dataclass(frozen=True)
class ZoneRow:
    """One zone with its heart rate range and the time spent in it."""

    label: str
    lower_bpm: int | None
    upper_bpm: int | None
    duration_s: float
    share: float


@dataclass(frozen=True)
class ZoneSummary:
    """Time per zone, or the reason it cannot be shown."""

    rows: list[ZoneRow]
    hr_max: HrMax | None = None
    hr_max_source: str = ""
    reason: str = ""


def suunto_hr_max(workout: Workout) -> int | None:
    """Return the HRmax set on the watch at the time of the workout (hrdata.userMaxHR)."""
    value = (workout.raw_summary.get("hrdata") or {}).get("userMaxHR")
    return value if isinstance(value, int) and value > 0 else None


def hr_max_for(session: Session, workout: Workout, zone: ZoneInfo) -> HrMax | None:
    """Pick the HRmax that applied on the day of the workout."""
    workout_date = workout.start_time.astimezone(zone).date()
    profile = profile_valid_on(session, workout.account_id, workout_date)
    profile_hr_max = profile.hr_max if profile else None
    birth_year = birth_year_of(session, workout.account_id)
    return resolve_hr_max(profile_hr_max, suunto_hr_max(workout), birth_year, workout_date.year)


def zone_rows(limits_bpm: list[float], totals_s: list[float]) -> list[ZoneRow]:
    """Combine the zone limits and the time per zone into rows."""
    total_s = sum(totals_s) or 1.0
    uppers = [round(limit) for limit in limits_bpm]
    lowers = [None, *uppers[:-1]]
    return [
        ZoneRow(
            ZONE_LABELS[index],
            lowers[index],
            uppers[index],
            totals_s[index],
            totals_s[index] / total_s,
        )
        for index in range(len(totals_s))
    ]


def no_zones_reason(workout: Workout) -> str:
    """Explain why the workout has no time per zone, or return '' when it can have one."""
    coverage = workout.hr_coverage or 0.0
    if coverage >= MIN_HEART_RATE_COVERAGE:
        return ""
    if coverage == 0.0:
        return "Bij deze workout is geen hartslag gemeten."
    return f"Hartslag gemeten bij {coverage:.0%} van de tijd; tijd per zone vraagt minimaal 80 %."


def zone_summary(session: Session, workout: Workout, zone: ZoneInfo) -> ZoneSummary:
    """Compute time per zone (% HRmax, 50-60-70-80-90-100) for the workout page."""
    reason = no_zones_reason(workout)
    if reason:
        return ZoneSummary([], reason=reason)
    hr_max = hr_max_for(session, workout, zone)
    if hr_max is None:
        return ZoneSummary([], reason="Geen HRmax bekend. Vul een profiel in bij het account.")
    limits_bpm = zone_limits_from_hr_max(hr_max.bpm)
    samples = chart_samples(session, workout.id)
    durations_s = sample_durations_s([sample.ts for sample in samples])
    totals_s = time_in_zones_s([sample.hr for sample in samples], durations_s, limits_bpm)
    source = HR_MAX_SOURCE_LABELS[hr_max.source]
    return ZoneSummary(zone_rows(limits_bpm, totals_s), hr_max, source)
