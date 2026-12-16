"""Synchronisation against PostGIS with a mocked Sports Tracker (respx, no live calls)."""

from datetime import date
from pathlib import Path

import pytest
import respx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from move.db.models import (
    Account,
    ActivityType,
    RawFile,
    Workout,
    WorkoutHrv,
    WorkoutLap,
    WorkoutSample,
    WorkoutSuuntoThresholds,
)
from move.db.queries.accounts import create_account
from move.db.queries.import_failures import MAX_IMPORT_ATTEMPTS
from move.db.queries.profiles import save_profile
from move.importer.summary import list_item_hash
from move.importer.sync import sync_account, workouts_to_import
from tests.sync_helpers import (
    TEST_ENCRYPTION_KEY,
    WORKOUTS_URL,
    client_without_waiting,
    mock_fit_downloads,
    workout_list,
)

pytestmark = pytest.mark.integration
WALK_KEY = "synthetic0000000000walk1"


@pytest.fixture(autouse=True)
def encryption_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Use a test key for MOVE_ENCRYPTION_KEY."""
    monkeypatch.setattr("move.security.encryption.configured_key", lambda: TEST_ENCRYPTION_KEY)


@pytest.fixture
def account_id(session: Session) -> int:
    """An account with a (fake) session key."""
    return create_account(session, "Testaccount", "fake-session-key").id


def run_sync(session: Session, account_id: int, rawdata_dir: Path):
    """Synchronise the account with the mocked API."""
    return sync_account(session, account_id, client_without_waiting, rawdata_dir)


def workout_by_key(session: Session, workout_key: str) -> Workout:
    """Return a workout by its key."""
    return session.scalar(select(Workout).where(Workout.workout_key == workout_key))


def count(session: Session, model, workout_id: int) -> int:
    """Count the rows of a detail table for one workout."""
    return session.scalar(select(func.count()).where(model.workout_id == workout_id))


def test_only_new_and_changed_workouts_are_imported_newest_first() -> None:
    items = workout_list()["payload"]
    known = {items[0]["workoutKey"]: list_item_hash(items[0]), items[1]["workoutKey"]: "old"}
    pending = workouts_to_import(items, known, {})
    assert [(item["workoutKey"], is_new) for item, is_new in pending] == [
        ("synthetic000000000indoor1", False),
        ("synthetic00000000000swim1", True),
    ]


def test_items_given_up_on_are_skipped_until_they_change() -> None:
    items = workout_list()["payload"]
    swim = items[2]
    given_up = {swim["workoutKey"]: list_item_hash(swim)}
    pending_keys = [item["workoutKey"] for item, _ in workouts_to_import(items, {}, given_up)]
    assert swim["workoutKey"] not in pending_keys and len(pending_keys) == 2
    changed = {swim["workoutKey"]: "an older hash"}
    assert len(workouts_to_import(items, {}, changed)) == 3


@respx.mock
def test_first_sync_imports_summaries_samples_routes_and_raw_files(
    session, account_id, tmp_path
) -> None:
    respx.get(WORKOUTS_URL).respond(json=workout_list())
    mock_fit_downloads(respx.mock)
    run = run_sync(session, account_id, tmp_path)
    assert (run.status, run.new_count, run.error_count) == ("succeeded", 3, 0)
    walk = workout_by_key(session, WALK_KEY)
    assert (walk.source, walk.device_name, walk.hr_coverage) == ("fit", "Suunto Vertical", 0.0)
    assert walk.cleaning_report["gps_points_removed"] == 1
    assert count(session, WorkoutSample, walk.id) == 60
    assert session.scalar(func.ST_NPoints(walk.route)) == 29  # 30 positions minus the spike
    raw_file = session.scalar(select(RawFile).where(RawFile.workout_id == walk.id))
    assert (tmp_path / raw_file.path).read_bytes()[8:12] == b".FIT"
    assert raw_file.path == f"{account_id}/{WALK_KEY}.fit"


@respx.mock
def test_indoor_ride_keeps_laps_and_rr_intervals_and_old_swim_only_a_summary(
    session, account_id, tmp_path
) -> None:
    respx.get(WORKOUTS_URL).respond(json=workout_list())
    mock_fit_downloads(respx.mock)
    run_sync(session, account_id, tmp_path)
    ride = workout_by_key(session, "synthetic000000000indoor1")
    assert ride.hr_coverage == 1.0 and ride.route is None
    assert count(session, WorkoutLap, ride.id) == 2
    rr = session.scalar(select(WorkoutHrv.rr_intervals_ms).where(WorkoutHrv.workout_id == ride.id))
    assert rr == [500.0, 500.0, 510.0, 490.0, 500.0]
    thresholds = session.get(WorkoutSuuntoThresholds, ride.id)
    assert (thresholds.aerobic_threshold_bpm, thresholds.anaerobic_threshold_bpm) == (138.5, 162.0)
    swim = workout_by_key(session, "synthetic00000000000swim1")
    assert (swim.source, count(session, WorkoutSample, swim.id)) == ("summary", 0)


@respx.mock
def test_second_sync_downloads_nothing_and_creates_no_duplicates(
    session, account_id, tmp_path
) -> None:
    respx.get(WORKOUTS_URL).respond(json=workout_list())
    fit_routes = mock_fit_downloads(respx.mock)
    run_sync(session, account_id, tmp_path)
    second_run = run_sync(session, account_id, tmp_path)
    assert (second_run.new_count, second_run.updated_count) == (0, 0)
    assert all(route.call_count == 1 for route in fit_routes.values())
    assert session.scalar(select(func.count()).select_from(Workout)) == 3


@respx.mock
def test_changed_list_item_is_imported_again_without_doubling_samples(
    session, account_id, tmp_path
) -> None:
    list_route = respx.get(WORKOUTS_URL).respond(json=workout_list())
    fit_routes = mock_fit_downloads(respx.mock)
    run_sync(session, account_id, tmp_path)
    changed = workout_list()
    changed["payload"][0]["totalTime"] = 61.0
    list_route.respond(json=changed)
    run = run_sync(session, account_id, tmp_path)
    walk = workout_by_key(session, WALK_KEY)
    assert (run.new_count, run.updated_count) == (0, 1)
    assert (walk.duration_s, count(session, WorkoutSample, walk.id)) == (61.0, 60)
    assert fit_routes[WALK_KEY].call_count == 2


@respx.mock
def test_rejected_session_key_fails_the_run_and_flags_the_account(
    session, account_id, tmp_path
) -> None:
    respx.get(WORKOUTS_URL).respond(403, json={"error": {"description": "Forbidden"}})
    run = run_sync(session, account_id, tmp_path)
    assert run.status == "failed"
    assert "nieuwe sleutel" in run.error_message
    assert session.get(Account, account_id).needs_new_key is True


@respx.mock
def test_unknown_activity_becomes_other_and_missing_fit_keeps_the_summary(
    session, account_id, tmp_path
) -> None:
    envelope = workout_list()
    envelope["payload"] = envelope["payload"][:1]
    envelope["payload"][0]["activityId"] = 999
    respx.get(WORKOUTS_URL).respond(json=envelope)
    respx.get(url__regex=r".*/exportFit/.*").respond(404)
    run = run_sync(session, account_id, tmp_path)
    walk = workout_by_key(session, WALK_KEY)
    assert (run.status, walk.source, walk.activity_id) == ("succeeded", "summary", 999)
    assert session.get(ActivityType, 999).name == "Unknown 999"


@respx.mock
def test_broken_fit_is_skipped_and_counted_as_error(session, account_id, tmp_path) -> None:
    respx.get(WORKOUTS_URL).respond(json=workout_list())
    respx.get(url__regex=rf".*/exportFit/{WALK_KEY}").respond(content=b"not a FIT file")
    mock_fit_downloads(respx.mock)  # registered later, so the broken walk above wins
    run = run_sync(session, account_id, tmp_path)
    assert (run.status, run.new_count, run.error_count) == ("succeeded", 2, 1)
    assert workout_by_key(session, WALK_KEY) is None
    assert "opnieuw" in run.error_message


@respx.mock
def test_a_workout_that_fails_three_times_is_no_longer_downloaded(
    session, account_id, tmp_path
) -> None:
    respx.get(WORKOUTS_URL).respond(json=workout_list())
    broken = respx.get(url__regex=rf".*/exportFit/{WALK_KEY}").respond(content=b"not a FIT file")
    mock_fit_downloads(respx.mock)
    for _ in range(MAX_IMPORT_ATTEMPTS):
        assert run_sync(session, account_id, tmp_path).error_count == 1
    run = run_sync(session, account_id, tmp_path)
    assert (run.error_count, broken.call_count) == (0, MAX_IMPORT_ATTEMPTS)


@respx.mock
def test_heart_rates_above_profile_hr_max_are_removed_on_import(
    session, account_id, tmp_path
) -> None:
    profile = {"valid_from": date(2030, 1, 1), "sex": "male", "birth_year": 1980, "hr_max": 100}
    save_profile(session, account_id, profile)  # later than the ride: the earliest profile counts
    respx.get(WORKOUTS_URL).respond(json=workout_list())
    mock_fit_downloads(respx.mock)
    run_sync(session, account_id, tmp_path)
    ride = workout_by_key(session, "synthetic000000000indoor1")
    highest = select(func.max(WorkoutSample.hr)).where(WorkoutSample.workout_id == ride.id)
    assert session.scalar(highest) is None  # every value of about 120 bpm is above 110
    assert ride.hr_coverage == 0.0
