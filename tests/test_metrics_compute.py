"""The worker job that calculates workout metrics, on the synthetic FIT workouts."""

from contextlib import nullcontext
from datetime import date

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from move.analysis.workout_intensity import AnalysisSettings, ZoneModel
from move.db.models import Workout, WorkoutMetrics
from move.db.queries.accounts import create_account
from move.db.queries.metrics import clear_metrics
from move.db.queries.profiles import save_profile
from move.metrics import compute
from move.metrics.settings import (
    load_analysis_settings,
    save_analysis_settings,
    save_sync_interval,
    sync_interval_minutes,
)
from tests.sync_helpers import import_fixture_workouts

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
PROFILE = {
    "valid_from": date(2020, 1, 1),
    "sex": "male",
    "birth_year": 1980,
    "weight_kg": 75.0,
    "hr_max": None,
    "hr_rest": 60,
    "vo2max": 42.0,
}


@pytest.fixture
def account_id(session: Session, tmp_path) -> int:
    """An account with the walk, the indoor ride and the swim (summary only)."""
    account = create_account(session, "Metrics", "fake-key")
    import_fixture_workouts(session, account.id, tmp_path)
    return account.id


def run(session: Session) -> int:
    """Run the worker job on the test session."""
    return compute.compute_pending_metrics(lambda: nullcontext(session))


def metrics_by_activity(session: Session) -> dict[int, WorkoutMetrics]:
    """Stored metrics per Sports Tracker activity id (0 walk, 52 indoor ride, 21 swim)."""
    query = select(Workout.activity_id, WorkoutMetrics).join(WorkoutMetrics)
    return {activity_id: metrics for activity_id, metrics in session.execute(query)}


def test_nothing_is_calculated_without_a_profile(session: Session, account_id: int) -> None:
    assert run(session) == 0


def test_each_workout_gets_the_source_its_data_allows(session: Session, account_id: int) -> None:
    save_profile(session, account_id, PROFILE)
    assert run(session) == 3 and run(session) == 0
    stored = metrics_by_activity(session)
    assert stored[52].intensity_source == "heart_rate" and stored[52].trimp > 0
    assert stored[52].time_in_zones_s[2] == 39  # zone 2 with Suunto HRmax 182, as on the page
    assert stored[0].intensity_source == "speed_model" and stored[0].flat_speed_ms > 1.4
    assert stored[21].intensity_source == "met_table"
    swim_minutes = session.scalar(select(Workout.duration_s).where(Workout.activity_id == 21)) / 60
    assert stored[21].met_minutes == pytest.approx(5.8 * swim_minutes)  # swimming laps, not 4.0
    assert {metrics.algorithm_version for metrics in stored.values()} == {compute.ALGORITHM_VERSION}


def test_cleared_or_outdated_metrics_are_calculated_again(
    session: Session, account_id: int, monkeypatch
) -> None:
    save_profile(session, account_id, PROFILE)
    run(session)
    clear_metrics(session, account_id)
    assert run(session) == 3
    monkeypatch.setattr(compute, "ALGORITHM_VERSION", compute.ALGORITHM_VERSION + 1)
    assert run(session) == 3


def test_pages_of_one_walk_through_all_workouts_once(
    session: Session, account_id: int, monkeypatch
) -> None:
    save_profile(session, account_id, PROFILE)
    monkeypatch.setattr(compute, "BATCH_SIZE", 1)
    monkeypatch.setattr(compute, "compute_workout", lambda *_args: 0)  # nothing usable
    assert run(session) == 0  # three pages, then it stops instead of asking again
    monkeypatch.undo()
    monkeypatch.setattr(compute, "BATCH_SIZE", 1)
    assert run(session) == 3


def test_a_changed_profile_clears_the_metrics_of_its_account(
    session: Session, account_id: int
) -> None:
    save_profile(session, account_id, PROFILE)
    run(session)
    save_profile(session, account_id, {**PROFILE, "valid_from": date(2024, 5, 1), "hr_rest": 50})
    assert metrics_by_activity(session) == {}
    assert run(session) == 3


def test_settings_are_stored_and_fall_back_to_defaults(session: Session, monkeypatch) -> None:
    assert load_analysis_settings(session) == AnalysisSettings()
    karvonen = AnalysisSettings(ZoneModel("karvonen", (50, 60, 70, 80, 90, 100)))
    save_analysis_settings(session, karvonen)
    assert load_analysis_settings(session).zones.method == "karvonen"
    monkeypatch.setenv("MOVE_SYNC_INTERVAL_MINUTES", "120")
    assert sync_interval_minutes(session) == 120
    save_sync_interval(session, 30)
    assert sync_interval_minutes(session) == 30
