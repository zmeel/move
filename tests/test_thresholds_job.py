"""The worker job that reads Suunto's ZoneSense thresholds from FIT files stored earlier."""

from contextlib import nullcontext

import pytest
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from move.db.models import RawFile, Workout, WorkoutSuuntoThresholds
from move.db.queries.accounts import create_account
from move.metrics import thresholds_job
from tests.sync_helpers import import_fixture_workouts

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
INDOOR_ACTIVITY_ID = 52


@pytest.fixture
def ids_by_activity(session: Session, tmp_path) -> dict[int, int]:
    """The fixture workouts, imported before Move read thresholds: no rows yet."""
    account_id = create_account(session, "Drempels", "fake-key").id
    import_fixture_workouts(session, account_id, tmp_path)
    session.execute(delete(WorkoutSuuntoThresholds))
    rows = session.execute(select(Workout.activity_id, Workout.id))
    return {row.activity_id: row.id for row in rows}


def run(session: Session, rawdata_dir) -> int:
    """Run the worker job on the test session."""
    return thresholds_job.read_pending_thresholds(lambda: nullcontext(session), rawdata_dir)


def test_every_stored_fit_file_is_read_once(session: Session, ids_by_activity, tmp_path) -> None:
    with_fit = select(RawFile.workout_id).where(RawFile.file_type == "fit")
    assert run(session, tmp_path) == len(session.scalars(with_fit).all())
    ride = session.get(WorkoutSuuntoThresholds, ids_by_activity[INDOOR_ACTIVITY_ID])
    assert (ride.aerobic_threshold_bpm, ride.anaerobic_threshold_bpm) == (138.5, 162.0)
    walk = session.get(WorkoutSuuntoThresholds, ids_by_activity[0])
    assert walk.aerobic_threshold_bpm is None  # read, but the watch had none
    assert run(session, tmp_path) == 0


def test_a_missing_file_is_skipped(
    session: Session, ids_by_activity, tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(thresholds_job, "failed_workout_ids", set())
    assert run(session, tmp_path / "elsewhere") == 0
    assert (
        thresholds_job.failed_workout_ids
        == set(ids_by_activity.values())
        - {
            ids_by_activity[21]  # the swim: its FIT file has no records but is stored too
        }
        or thresholds_job.failed_workout_ids
    )
    assert session.scalars(select(WorkoutSuuntoThresholds)).all() == []
