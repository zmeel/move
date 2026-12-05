"""Time per heart rate zone for the workout page (SPEC section 8.2).

Measured zones need heart rate for at least 80 % of the samples; they use the zone model of
the settings screen. HRmax comes from the profile valid on the workout date, else from the
HRmax set on the watch, else Tanaka. Walks and rides without heart rate show the zones the
speed model stored, as %VO2R: an estimate.
"""

from dataclasses import dataclass
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from move.analysis.heart_rate_zones import (
    MIN_HEART_RATE_COVERAGE,
    sample_durations_s,
    time_in_zones_s,
    zone_limits_from_hr_max,
    zone_limits_karvonen,
)
from move.analysis.hr_max import HrMax, resolve_hr_max, suunto_hr_max
from move.analysis.intensity_source import SPEED_MODEL
from move.analysis.workout_intensity import ZONES_ON_HR_MAX, ZONES_ON_KARVONEN, ZoneModel
from move.db.models import Workout, WorkoutMetrics
from move.db.queries.workout_detail import birth_year_of, chart_samples, profile_valid_on
from move.web.analyses.intensity_tab import zone_model_text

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
    """Time per zone, or the reason it cannot be shown; estimates use %VO2R instead of bpm."""

    rows: list[ZoneRow]
    hr_max: HrMax | None = None
    hr_max_source: str = ""
    reason: str = ""
    model_text: str = ""
    unit: str = "bpm"
    is_estimate: bool = False


def hr_max_for(session: Session, workout: Workout, zone: ZoneInfo) -> HrMax | None:
    """Pick the HRmax that applied on the day of the workout."""
    workout_date = workout.start_time.astimezone(zone).date()
    profile = profile_valid_on(session, workout.account_id, workout_date)
    profile_hr_max = profile.hr_max if profile else None
    birth_year = birth_year_of(session, workout.account_id)
    return resolve_hr_max(
        profile_hr_max, suunto_hr_max(workout.raw_summary), birth_year, workout_date.year
    )


def hr_rest_for(session: Session, workout: Workout, zone: ZoneInfo) -> int | None:
    """Resting heart rate of the profile valid on the day of the workout."""
    workout_date = workout.start_time.astimezone(zone).date()
    profile = profile_valid_on(session, workout.account_id, workout_date)
    return profile.hr_rest if profile else None


def zone_rows(limits: list[float], totals_s: list[float]) -> list[ZoneRow]:
    """Combine the zone limits and the time per zone into rows."""
    total_s = sum(totals_s) or 1.0
    uppers = [round(limit) for limit in limits]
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


def heart_rate_limits(
    hr_max_bpm: float, hr_rest_bpm: int | None, zones: ZoneModel
) -> tuple[list[float], str]:
    """Zone limits in bpm and the model that was used (Karvonen needs a resting heart rate)."""
    if zones.method == ZONES_ON_KARVONEN and hr_rest_bpm:
        limits = zone_limits_karvonen(hr_max_bpm, hr_rest_bpm, zones.limits_pct)
        return limits, zone_model_text(zones.limits_pct, ZONES_ON_KARVONEN)
    return zone_limits_from_hr_max(hr_max_bpm, zones.limits_pct), zone_model_text(
        zones.limits_pct, ZONES_ON_HR_MAX
    )


def measured_zones(
    session: Session, workout: Workout, zone: ZoneInfo, zones: ZoneModel
) -> ZoneSummary:
    """Time per zone from the measured heart rate, with the zone model of the settings."""
    hr_max = hr_max_for(session, workout, zone)
    if hr_max is None:
        return ZoneSummary([], reason="Geen HRmax bekend. Vul een profiel in bij het account.")
    hr_rest = hr_rest_for(session, workout, zone)
    limits_bpm, model_text = heart_rate_limits(hr_max.bpm, hr_rest, zones)
    samples = chart_samples(session, workout.id)
    durations_s = sample_durations_s([sample.ts for sample in samples])
    totals_s = time_in_zones_s([sample.hr for sample in samples], durations_s, limits_bpm)
    source = HR_MAX_SOURCE_LABELS[hr_max.source]
    return ZoneSummary(zone_rows(limits_bpm, totals_s), hr_max, source, model_text=model_text)


def estimated_zones(metrics: WorkoutMetrics, zones: ZoneModel) -> ZoneSummary:
    """Time per zone from the speed model: the same percentages, applied to %VO2R."""
    totals_s = [float(seconds) for seconds in metrics.time_in_zones_s]
    model_text = "–".join(f"{limit:g}" for limit in zones.limits_pct) + " % van de zuurstofreserve"
    rows = zone_rows(list(zones.limits_pct), totals_s)
    return ZoneSummary(rows, model_text=model_text, unit="% VO2R", is_estimate=True)


def zone_summary(
    session: Session,
    workout: Workout,
    zone: ZoneInfo,
    zones: ZoneModel,
    metrics: WorkoutMetrics | None,
) -> ZoneSummary:
    """Measured zones when heart rate covers 80 %, else the speed-model estimate if stored."""
    reason = no_zones_reason(workout)
    if not reason:
        return measured_zones(session, workout, zone, zones)
    if metrics and metrics.intensity_source == SPEED_MODEL and metrics.time_in_zones_s:
        return estimated_zones(metrics, zones)
    return ZoneSummary([], reason=reason)
