"""The spinning workouts of everyone, to find the sessions people did together."""

from sqlalchemy.orm import Session

from move.analysis.joint_sessions import TimedWorkout
from move.db.models import Account, SportType, Workout
from move.db.queries.workout_list import base_query

SPINNING_SPORT = "indoor_cycling"


def spinning_workouts(session: Session) -> list[TimedWorkout]:
    """Every spinning workout with its owner (user id, None for the admin) and time span."""
    query = base_query(Workout.id, Account.user_id, Workout.start_time, Workout.duration_s)
    rows = session.execute(query.where(SportType.code == SPINNING_SPORT))
    return [TimedWorkout(row.id, row.user_id, row.start_time, row.duration_s) for row in rows]
