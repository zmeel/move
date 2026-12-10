"""Reading the inputs for derived workout values and storing the results (workout_metrics)."""

from collections.abc import Collection
from datetime import date
from typing import Any

from sqlalchemy import delete, exists, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from move.db.advisory_locks import lock_metrics_for_clearing
from move.db.models import (
    ActivityType,
    AthleteProfile,
    SportType,
    Workout,
    WorkoutMetrics,
    WorkoutSample,
)

METRIC_SAMPLE_COLUMNS = (
    WorkoutSample.ts,
    WorkoutSample.hr,
    WorkoutSample.speed_ms,
    WorkoutSample.elevation_m,
    WorkoutSample.distance_m,
    WorkoutSample.temperature_c,
    WorkoutSample.power_w,
)


def workouts_needing_metrics(
    session: Session, version: int, limit: int, skip: Collection[int] = ()
) -> list[int]:
    """Workouts of accounts with a profile whose metrics are missing or older, newest first."""
    has_profile = exists().where(AthleteProfile.account_id == Workout.account_id)
    outdated = or_(WorkoutMetrics.workout_id.is_(None), WorkoutMetrics.algorithm_version < version)
    query = select(Workout.id).outerjoin(WorkoutMetrics, WorkoutMetrics.workout_id == Workout.id)
    query = query.where(has_profile, outdated, Workout.id.not_in(list(skip)))
    return list(session.scalars(query.order_by(Workout.start_time.desc()).limit(limit)))


def metric_samples(session: Session, workout_id: int) -> list[Any]:
    """The samples the analyses need, in time order."""
    query = select(*METRIC_SAMPLE_COLUMNS).where(WorkoutSample.workout_id == workout_id)
    return list(session.execute(query.order_by(WorkoutSample.ts)))


def profile_for_metrics(session: Session, account_id: int, on_date: date) -> AthleteProfile | None:
    """The profile valid on the date; for older workouts the earliest profile of the account."""
    profiles = select(AthleteProfile).where(AthleteProfile.account_id == account_id)
    valid = profiles.where(AthleteProfile.valid_from <= on_date)
    profile = session.scalar(valid.order_by(AthleteProfile.valid_from.desc()).limit(1))
    return profile or session.scalar(profiles.order_by(AthleteProfile.valid_from).limit(1))


def sport_of(session: Session, workout: Workout) -> SportType:
    """The Move sport of a workout, through its Sports Tracker activity."""
    query = select(SportType).join(ActivityType, ActivityType.sport_type_id == SportType.id)
    return session.scalars(query.where(ActivityType.activity_id == workout.activity_id)).one()


def save_metrics(session: Session, values: dict[str, Any]) -> None:
    """Insert or replace the metrics of one workout."""
    statement = insert(WorkoutMetrics).values(**values)
    changes = {name: statement.excluded[name] for name in values if name != "workout_id"}
    changes["calculated_at"] = func.now()  # the server default only applies to a new row
    session.execute(statement.on_conflict_do_update(index_elements=["workout_id"], set_=changes))


def clear_metrics(session: Session, account_id: int | None = None) -> None:
    """Delete derived values (of one account, or all) so the worker calculates them again.

    Call it before changing what the metrics depend on: it waits for running calculations.
    """
    lock_metrics_for_clearing(session)
    statement = delete(WorkoutMetrics)
    if account_id is not None:
        workout_ids = select(Workout.id).where(Workout.account_id == account_id)
        statement = statement.where(WorkoutMetrics.workout_id.in_(workout_ids))
    session.execute(statement)


def clear_metrics_of_activity(session: Session, activity_id: int) -> None:
    """Delete derived values of workouts of one activity, after its sport mapping changed."""
    lock_metrics_for_clearing(session)
    workout_ids = select(Workout.id).where(Workout.activity_id == activity_id)
    session.execute(delete(WorkoutMetrics).where(WorkoutMetrics.workout_id.in_(workout_ids)))


def clear_workout_metrics(session: Session, workout_id: int) -> None:
    """Delete the derived values of one workout, before it is imported again."""
    lock_metrics_for_clearing(session)
    session.execute(delete(WorkoutMetrics).where(WorkoutMetrics.workout_id == workout_id))
