"""Reading RR intervals for DFA alpha1 and storing the result per workout (workout_dfa)."""

from collections.abc import Collection
from typing import Any

from sqlalchemy import delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from move.db.advisory_locks import lock_metrics_for_clearing
from move.db.models import Workout, WorkoutDfa, WorkoutHrv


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
