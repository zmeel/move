"""The sync queue, due accounts, profile suggestions and the HRmax estimate."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from move.analysis.hr_max import tanaka_hr_max
from move.db.models import Account, SyncRun, Workout
from move.db.queries import sync_runs
from move.db.queries.accounts import create_account
from move.db.queries.profiles import profile_suggestions
from move.db.queries.sync_runs import (
    RUNS_KEPT_PER_ACCOUNT,
    accounts_due,
    delete_old_runs,
    fail_interrupted_runs,
    queue_sync,
    start_run,
)
from tests.sync_helpers import TEST_ENCRYPTION_KEY

INTERVAL = timedelta(hours=6)


@pytest.fixture(autouse=True)
def encryption_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Use a test key for MOVE_ENCRYPTION_KEY."""
    monkeypatch.setattr("move.security.encryption.configured_key", lambda: TEST_ENCRYPTION_KEY)


def test_tanaka_estimate_for_a_fifty_year_old() -> None:
    assert tanaka_hr_max(50) == 173  # 208 - 0.7 x 50 = 173


@pytest.mark.integration
def test_an_account_can_be_queued_only_once(session: Session) -> None:
    account = create_account(session, "Wachtrij", "key")
    assert queue_sync(session, account.id) is True
    assert queue_sync(session, account.id) is False
    run = start_run(session, account.id)
    assert run.status == "running"
    assert start_run(session, account.id) is None  # already running
    assert queue_sync(session, account.id) is False


@pytest.mark.integration
def test_a_run_queued_while_the_worker_starts_one_is_taken_over(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    account = create_account(session, "Tegelijk", "key")
    queue_sync(session, account.id)
    unseen = iter([None])  # the worker looked before the web app's run was committed
    real_active_run = sync_runs.active_run
    monkeypatch.setattr(sync_runs, "active_run", lambda *a: next(unseen, real_active_run(*a)))
    run = start_run(session, account.id)
    assert run is not None and run.status == "running"
    assert session.query(SyncRun).filter_by(account_id=account.id).count() == 1


@pytest.mark.integration
def test_old_runs_are_deleted_but_the_newest_ten_stay(session: Session) -> None:
    now = datetime.now(UTC)
    busy, quiet = create_account(session, "Druk", "key"), create_account(session, "Stil", "key")
    for days_ago in range(200, 200 - RUNS_KEPT_PER_ACCOUNT - 2, -1):
        session.add(
            SyncRun(account_id=busy.id, status="succeeded", started_at=now - timedelta(days_ago))
        )
    session.add(SyncRun(account_id=quiet.id, status="failed", started_at=now - timedelta(400)))
    session.flush()
    assert delete_old_runs(session, now) == 2  # the two oldest of the busy account
    assert session.query(SyncRun).filter_by(account_id=quiet.id).count() == 1


@pytest.mark.integration
def test_due_accounts_skip_recent_inactive_and_rejected_ones(session: Session) -> None:
    now = datetime.now(UTC)
    fresh, recent, inactive, rejected = (
        create_account(session, name, "key") for name in ("Nieuw", "Recent", "Uit", "Geweigerd")
    )
    session.add(SyncRun(account_id=recent.id, status="succeeded", started_at=now))
    inactive.is_active = False
    rejected.needs_new_key = True
    session.flush()
    assert accounts_due(session, now, INTERVAL) == [fresh.id]
    queue_sync(session, rejected.id)  # asking explicitly overrides the rejected key
    assert set(accounts_due(session, now, INTERVAL)) == {fresh.id, rejected.id}


@pytest.mark.integration
def test_runs_left_running_by_a_stopped_worker_are_failed(session: Session) -> None:
    account = create_account(session, "Gestopt", "key")
    run = start_run(session, account.id)
    assert fail_interrupted_runs(session) == 1
    session.refresh(run)
    assert run.status == "failed" and "Onderbroken" in run.error_message


@pytest.mark.integration
def test_profile_suggestions_come_from_the_latest_workout(session: Session) -> None:
    account = create_account(session, "Profiel", "key")
    for days_ago, hr_max, vo2max in ((10, 185, 40.0), (1, 182, 42.5)):
        session.add(workout_with(account, days_ago, hr_max, vo2max))
    session.flush()
    suggestions = profile_suggestions(session, account.id)
    assert (suggestions.hr_max, suggestions.vo2max) == (182, 42.5)


def workout_with(account: Account, days_ago: int, hr_max: int, vo2max: float) -> Workout:
    """A minimal workout with an HRmax setting and a VO2max."""
    return Workout(
        account_id=account.id,
        workout_key=f"profile{days_ago}",
        activity_id=0,
        start_time=datetime.now(UTC) - timedelta(days=days_ago),
        duration_s=60.0,
        list_item_hash="x" * 64,
        raw_summary={"hrdata": {"userMaxHR": hr_max}},
        vo2max=vo2max,
    )
