"""Database rules that the schema enforces: computed positions, checks and cascades."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from move.db.models import Account, Workout, WorkoutSample

pytestmark = pytest.mark.integration

WALKING_ACTIVITY_ID = 0
START = datetime(2024, 1, 1, 8, 0, tzinfo=UTC)


def add_workout(session: Session, **overrides) -> Workout:
    """Add an account with one minimal walking workout and return the workout."""
    account = Account(display_name="Test account")
    session.add(account)
    session.flush()
    values = {
        "account_id": account.id,
        "workout_key": "key-1",
        "start_time": START,
        "activity_id": WALKING_ACTIVITY_ID,
        "duration_s": 60.0,
        "list_item_hash": "hash",
        "raw_summary": {},
    }
    workout = Workout(**(values | overrides))
    session.add(workout)
    session.flush()
    return workout


def test_sample_position_is_computed_from_lat_and_lon(session: Session) -> None:
    workout = add_workout(session)
    session.add(WorkoutSample(workout_id=workout.id, ts=START, lat=52.0, lon=3.0))
    session.flush()
    position = select(func.ST_X(WorkoutSample.position), func.ST_Y(WorkoutSample.position))
    assert tuple(session.execute(position).one()) == (3.0, 52.0)


def test_unknown_source_is_rejected(session: Session) -> None:
    with pytest.raises(IntegrityError, match="ck_workouts_source"):
        add_workout(session, source="gpx")


def test_deleting_an_account_deletes_its_workouts_and_samples(session: Session) -> None:
    workout = add_workout(session)
    session.add(WorkoutSample(workout_id=workout.id, ts=START))
    session.flush()
    session.delete(session.get(Account, workout.account_id))
    session.flush()
    session.expire_all()
    assert session.scalar(select(func.count()).select_from(WorkoutSample)) == 0
    assert session.scalar(select(func.count()).select_from(Workout)) == 0
