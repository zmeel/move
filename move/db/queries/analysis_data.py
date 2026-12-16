"""Workouts with their stored metrics, as input for the analyses screen and the dashboard."""

from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from move.db.models import (
    AthleteProfile,
    SportType,
    Workout,
    WorkoutDfa,
    WorkoutMetrics,
    WorkoutSuuntoThresholds,
)
from move.db.queries.workout_list import WorkoutFilter, apply_filter, base_query


@dataclass(frozen=True)
class AnalysisWorkout:
    """One workout with summary values (SI units) and, if calculated, its metrics."""

    id: int
    day: date
    start_time: datetime
    account_id: int
    sport_code: str
    sport_name: str
    counts_as_strength: bool
    duration_s: float
    distance_m: float | None
    ascent_m: float | None
    avg_hr: int | None
    avg_speed_ms: float | None
    suunto_tss: float | None
    suunto_pte: float | None
    vo2max: float | None
    intensity_source: str | None
    trimp: float | None
    met_minutes: float | None
    moderate_min: float | None
    vigorous_min: float | None
    time_in_zones_s: list[int] | None
    flat_speed_ms: float | None
    estimated_power_w: float | None
    best_power_w: dict[int, float]
    seiler_zones_s: list[int] | None = None
    zone_method: str | None = None
    hrvt1_bpm: float | None = None
    suunto_aerobic_threshold_bpm: float | None = None
    suunto_anaerobic_threshold_bpm: float | None = None


WORKOUT_COLUMNS = (
    Workout.id,
    Workout.start_time,
    Workout.account_id,
    SportType.code,
    SportType.name_nl,
    SportType.counts_as_strength,
    Workout.duration_s,
    Workout.distance_m,
    Workout.ascent_m,
    Workout.avg_hr,
    Workout.avg_speed_ms,
    Workout.suunto_tss,
    Workout.suunto_pte,
    Workout.vo2max,
)
METRIC_COLUMNS = (
    WorkoutMetrics.intensity_source,
    WorkoutMetrics.trimp,
    WorkoutMetrics.met_minutes,
    WorkoutMetrics.moderate_min,
    WorkoutMetrics.vigorous_min,
    WorkoutMetrics.time_in_zones_s,
    WorkoutMetrics.seiler_zones_s,
    WorkoutMetrics.zone_method,
    WorkoutMetrics.flat_speed_ms,
    WorkoutMetrics.estimated_power_w,
    WorkoutMetrics.best_power_5min_w,
    WorkoutMetrics.best_power_20min_w,
    WorkoutMetrics.best_power_60min_w,
    WorkoutDfa.hrvt1_bpm,
    WorkoutSuuntoThresholds.aerobic_threshold_bpm.label("suunto_aerobic_threshold_bpm"),
    WorkoutSuuntoThresholds.anaerobic_threshold_bpm.label("suunto_anaerobic_threshold_bpm"),
)
BEST_POWER_WINDOWS_S = (300, 1200, 3600)


def workout_from(row, zone: ZoneInfo) -> AnalysisWorkout:
    """Build an AnalysisWorkout from a query row; the day is the local date."""
    values = row._asdict()
    powers = [values.pop(f"best_power_{window // 60}min_w") for window in BEST_POWER_WINDOWS_S]
    best = {
        window: power for window, power in zip(BEST_POWER_WINDOWS_S, powers, strict=True) if power
    }
    values["sport_code"], values["sport_name"] = values.pop("code"), values.pop("name_nl")
    day = row.start_time.astimezone(zone).date()
    return AnalysisWorkout(day=day, best_power_w=best, **values)


def analysis_workouts(
    session: Session, workout_filter: WorkoutFilter, zone: ZoneInfo
) -> list[AnalysisWorkout]:
    """All workouts matching the filter, oldest first, with their metrics where calculated."""
    query = base_query(*WORKOUT_COLUMNS, *METRIC_COLUMNS)
    query = query.outerjoin(WorkoutMetrics, WorkoutMetrics.workout_id == Workout.id)
    query = query.outerjoin(WorkoutDfa, WorkoutDfa.workout_id == Workout.id)
    query = query.outerjoin(
        WorkoutSuuntoThresholds, WorkoutSuuntoThresholds.workout_id == Workout.id
    )
    query = apply_filter(query, workout_filter).order_by(Workout.start_time)
    return [workout_from(row, zone) for row in session.execute(query)]


def resting_heart_rates(session: Session, workout_filter: WorkoutFilter) -> list[tuple[date, int]]:
    """Resting heart rate per profile start date of the filter's accounts (SPEC 8.5 trend)."""
    query = select(AthleteProfile.valid_from, AthleteProfile.hr_rest).where(
        AthleteProfile.hr_rest.is_not(None)
    )
    if workout_filter.visible_account_ids is not None:
        query = query.where(AthleteProfile.account_id.in_(workout_filter.visible_account_ids))
    if workout_filter.account_id is not None:
        query = query.where(AthleteProfile.account_id == workout_filter.account_id)
    return [(row.valid_from, row.hr_rest) for row in session.execute(query.order_by("valid_from"))]
