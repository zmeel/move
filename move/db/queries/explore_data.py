"""Workouts of several people with all their numbers, for the Verkennen tab of the analyses."""

from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import Select
from sqlalchemy.orm import Session

from move.db.models import (
    Account,
    SportType,
    Workout,
    WorkoutDfa,
    WorkoutMetrics,
    WorkoutSuuntoThresholds,
)
from move.db.queries.workout_list import base_query

WORKOUT_VALUE_COLUMNS = (
    Workout.duration_s,
    Workout.distance_m,
    Workout.ascent_m,
    Workout.descent_m,
    Workout.avg_hr,
    Workout.max_hr,
    Workout.avg_speed_ms,
    Workout.max_speed_ms,
    Workout.avg_cadence,
    Workout.avg_power_w,
    Workout.energy_kcal,
    Workout.steps,
    Workout.suunto_tss,
    Workout.suunto_pte,
    Workout.suunto_recovery_time_s,
    Workout.vo2max,
    Workout.hr_coverage,
)
METRIC_VALUE_COLUMNS = (
    WorkoutMetrics.trimp,
    WorkoutMetrics.met_minutes,
    WorkoutMetrics.moderate_min,
    WorkoutMetrics.vigorous_min,
    WorkoutMetrics.efficiency_factor,
    WorkoutMetrics.decoupling_pct,
    WorkoutMetrics.flat_speed_ms,
    WorkoutMetrics.estimated_power_w,
    WorkoutMetrics.best_power_5min_w,
    WorkoutMetrics.best_power_20min_w,
    WorkoutMetrics.best_power_60min_w,
)
DFA_VALUE_COLUMNS = (
    WorkoutDfa.hrvt1_bpm,
    WorkoutDfa.alpha1_median,
    WorkoutSuuntoThresholds.aerobic_threshold_bpm.label("suunto_aerobic_threshold_bpm"),
    WorkoutSuuntoThresholds.anaerobic_threshold_bpm.label("suunto_anaerobic_threshold_bpm"),
)
VALUE_COLUMNS = (*WORKOUT_VALUE_COLUMNS, *METRIC_VALUE_COLUMNS, *DFA_VALUE_COLUMNS)
VALUE_KEYS = tuple(column.key for column in VALUE_COLUMNS)


@dataclass(frozen=True)
class ExploreWorkout:
    """One workout: its owner (user id, None for the admin), sport and values in SI units."""

    id: int
    start_time: datetime
    day: date
    owner: int | None
    sport_code: str
    values: dict[str, float | None]


def explore_workout(row, zone: ZoneInfo) -> ExploreWorkout:
    """Build an ExploreWorkout from a query row; the day is the local date."""
    values = {key: None if row[key] is None else float(row[key]) for key in VALUE_KEYS}
    day = row["start_time"].astimezone(zone).date()
    return ExploreWorkout(row["id"], row["start_time"], day, row["user_id"], row["code"], values)


def with_derived_values(query: Select) -> Select:
    """Join the metrics, DFA alpha1 and Suunto thresholds of each workout, where they exist."""
    query = query.outerjoin(WorkoutMetrics, WorkoutMetrics.workout_id == Workout.id)
    query = query.outerjoin(WorkoutDfa, WorkoutDfa.workout_id == Workout.id)
    return query.outerjoin(
        WorkoutSuuntoThresholds, WorkoutSuuntoThresholds.workout_id == Workout.id
    )


def explore_workouts(
    session: Session, account_ids: frozenset[int], period: tuple[datetime, datetime], zone: ZoneInfo
) -> list[ExploreWorkout]:
    """The workouts of these accounts that start in [start, end), oldest first."""
    start, end = period
    query = base_query(
        Workout.id,
        Workout.start_time,
        Account.user_id,
        SportType.code,
        *VALUE_COLUMNS,
    )
    query = with_derived_values(query).where(Workout.account_id.in_(account_ids))
    query = query.where(Workout.start_time >= start, Workout.start_time < end)
    rows = session.execute(query.order_by(Workout.start_time, Workout.id)).mappings()
    return [explore_workout(row, zone) for row in rows]
