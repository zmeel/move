"""Re-import drops metrics; clearing waits; recalculating and settings update their time."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from move.db.advisory_locks import lock_metrics_for_reading
from move.db.models import AppSetting, Workout, WorkoutMetrics
from move.db.queries.accounts import create_account
from move.db.queries.app_settings import write_setting
from move.db.queries.metrics import clear_metrics, save_metrics
from move.db.queries.workouts import upsert_workout
from tests.geo_helpers import add_route_workout

LOCK_TIMEOUT = "SET lock_timeout = '200ms'"


def add_metrics(session: Session, workout_id: int) -> None:
    """Store a metrics row for the workout."""
    session.add(
        WorkoutMetrics(workout_id=workout_id, intensity_source="heart_rate", algorithm_version=1)
    )
    session.flush()


@pytest.mark.integration
def test_importing_a_workout_again_drops_its_metrics(session: Session) -> None:
    account = create_account(session, "Opnieuw", "key")
    workout_id = add_route_workout(session, account.id, "LINESTRING(5 45, 5.01 45)", 1)
    add_metrics(session, workout_id)
    workout_key = session.get(Workout, workout_id).workout_key
    assert upsert_workout(session, account.id, {"workout_key": workout_key}).id == workout_id
    assert (
        session.scalar(
            select(WorkoutMetrics.workout_id).where(WorkoutMetrics.workout_id == workout_id)
        )
        is None
    )


@pytest.mark.integration
def test_clearing_metrics_waits_for_a_running_calculation(engine: Engine) -> None:
    with Session(engine) as calculating, Session(engine) as clearing:
        lock_metrics_for_reading(calculating)
        clearing.execute(select(1)).all()
        clearing.connection().exec_driver_sql(LOCK_TIMEOUT)
        with pytest.raises(Exception, match="lock timeout"):
            clear_metrics(clearing, account_id=-1)
        calculating.rollback()


@pytest.mark.integration
def test_calculating_again_updates_calculated_at(session: Session) -> None:
    account = create_account(session, "Later", "key")
    workout_id = add_route_workout(session, account.id, "LINESTRING(5 45, 5.01 45)", 1)
    long_ago = datetime(2020, 1, 1, tzinfo=UTC)
    session.add(
        WorkoutMetrics(
            workout_id=workout_id,
            intensity_source="met_table",
            algorithm_version=1,
            calculated_at=long_ago,
        )
    )
    session.flush()
    values = {"workout_id": workout_id, "intensity_source": "heart_rate", "algorithm_version": 2}
    save_metrics(session, values)
    session.expire_all()
    assert session.get(WorkoutMetrics, workout_id).calculated_at > long_ago


@pytest.mark.integration
def test_writing_a_setting_again_updates_updated_at(session: Session) -> None:
    long_ago = datetime(2020, 1, 1, tzinfo=UTC)
    session.add(AppSetting(key="test.setting", value={"a": 1}, updated_at=long_ago))
    session.flush()
    write_setting(session, "test.setting", {"a": 2})
    session.expire_all()
    stored = session.get(AppSetting, "test.setting")
    assert stored.value == {"a": 2} and stored.updated_at > long_ago
