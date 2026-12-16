"""Reading RR intervals for DFA alpha1 and storing the result per workout (workout_dfa)."""

from collections.abc import Collection
from datetime import datetime
from typing import Any

from sqlalchemy import Select, delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from move.db.advisory_locks import lock_metrics_for_clearing
from move.db.models import (
    ActivityType,
    SportType,
    Workout,
    WorkoutDfa,
    WorkoutHrv,
    WorkoutSuuntoThresholds,
)


def workouts_needing_dfa(
    session: Session, version: int, limit: int, below_id: int | None, skip: Collection[int] = ()
) -> list[int]:
    """Ids of workouts with RR intervals whose DFA row is missing or older, highest id first.

    Pages go down from below_id, so a caller walks the list once; skip holds earlier failures.
    """
    outdated = or_(WorkoutDfa.workout_id.is_(None), WorkoutDfa.algorithm_version < version)
    query = select(WorkoutHrv.workout_id).outerjoin(WorkoutDfa).where(outdated)
    query = query.where(WorkoutHrv.workout_id.not_in(list(skip)))
    if below_id is not None:
        query = query.where(WorkoutHrv.workout_id < below_id)
    return list(session.scalars(query.order_by(WorkoutHrv.workout_id.desc()).limit(limit)))


def rr_intervals_for_dfa(session: Session, workout_id: int) -> list[float]:
    """The RR intervals of a workout, locked against a re-import until the result is stored."""
    query = select(WorkoutHrv.rr_intervals_ms).where(WorkoutHrv.workout_id == workout_id)
    return list(session.scalar(query.with_for_update(read=True)) or [])


def save_dfa(session: Session, values: dict[str, Any]) -> None:
    """Insert or replace the DFA row of one workout."""
    statement = insert(WorkoutDfa).values(**values)
    changes = {name: statement.excluded[name] for name in values if name != "workout_id"}
    changes["calculated_at"] = func.now()  # the server default only applies to a new row
    session.execute(statement.on_conflict_do_update(index_elements=["workout_id"], set_=changes))


def dfa_of(session: Session, workout_id: int) -> WorkoutDfa | None:
    """The stored DFA row of a workout, if any."""
    return session.get(WorkoutDfa, workout_id)


def rr_intervals(session: Session, workout_id: int) -> list[float]:
    """The RR intervals of a workout, empty when it has none."""
    query = select(WorkoutHrv.rr_intervals_ms).where(WorkoutHrv.workout_id == workout_id)
    return list(session.scalar(query) or [])


def clear_dfa(session: Session, account_id: int) -> None:
    """Delete the DFA rows of an account, after its alpha1 levels may have changed.

    Waits for running calculations, like clear_metrics, so none stores the old levels.
    """
    lock_metrics_for_clearing(session)
    workout_ids = select(Workout.id).where(Workout.account_id == account_id)
    session.execute(delete(WorkoutDfa).where(WorkoutDfa.workout_id.in_(workout_ids)))


def window_threshold_query() -> Select:
    """Windows and Suunto thresholds per workout, with the workout's sport for filtering."""
    return (
        select(
            WorkoutDfa.window_hr_bpm,
            WorkoutDfa.window_alpha1,
            WorkoutSuuntoThresholds.aerobic_threshold_bpm,
            WorkoutSuuntoThresholds.anaerobic_threshold_bpm,
        )
        .join(Workout, Workout.id == WorkoutDfa.workout_id)
        .join(WorkoutSuuntoThresholds, WorkoutSuuntoThresholds.workout_id == Workout.id)
        .join(ActivityType, ActivityType.activity_id == Workout.activity_id)
        .join(SportType, SportType.id == ActivityType.sport_type_id)
    )


def windows_with_thresholds(
    session: Session, account_id: int, start: datetime, end: datetime, sport_codes: Collection[str]
) -> list[Any]:
    """Per workout of these sports of the account started in [start, end) with Suunto
    thresholds: the heart rate and alpha1 of its windows and its two thresholds."""
    query = window_threshold_query().where(
        Workout.account_id == account_id,
        Workout.start_time >= start,
        Workout.start_time < end,
        SportType.code.in_(list(sport_codes)),
    )
    return list(session.execute(query))
