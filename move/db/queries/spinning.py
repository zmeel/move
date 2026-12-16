"""The spinning workouts of everyone, to find the sessions people did together."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from move.analysis.joint_sessions import TimedWorkout
from move.db.models import Account, SportType, Workout, WorkoutMetrics, WorkoutSample
from move.db.queries.workout_list import base_query

SPINNING_SPORT = "indoor_cycling"


def spinning_workouts(session: Session) -> list[TimedWorkout]:
    """Every spinning workout with its owner (user id, None for the admin) and time span."""
    query = base_query(Workout.id, Account.user_id, Workout.start_time, Workout.duration_s)
    rows = session.execute(query.where(SportType.code == SPINNING_SPORT))
    return [TimedWorkout(row.id, row.user_id, row.start_time, row.duration_s) for row in rows]


def trimp_by_workout(session: Session, workout_ids: list[int]) -> dict[int, float]:
    """The Banister TRIMP of each of these workouts that has one."""
    query = select(WorkoutMetrics.workout_id, WorkoutMetrics.trimp).where(
        WorkoutMetrics.workout_id.in_(workout_ids), WorkoutMetrics.trimp.is_not(None)
    )
    return {row.workout_id: row.trimp for row in session.execute(query)}


def pte_by_workout(session: Session, workout_ids: list[int]) -> dict[int, float]:
    """Suunto's Peak Training Effect of each of these workouts that has one."""
    query = select(Workout.id, Workout.suunto_pte).where(
        Workout.id.in_(workout_ids), Workout.suunto_pte.is_not(None)
    )
    return {row.id: row.suunto_pte for row in session.execute(query)}


def ddfa_samples(session: Session, workout_id: int) -> list[Any]:
    """(ts, ddfa) of the samples where the watch gave Suunto's DFA alpha1, in time order."""
    query = select(WorkoutSample.ts, WorkoutSample.ddfa).where(
        WorkoutSample.workout_id == workout_id, WorkoutSample.ddfa.is_not(None)
    )
    return list(session.execute(query.order_by(WorkoutSample.ts)))
