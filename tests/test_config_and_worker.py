"""Settings come from the environment; the worker checks for due accounts every minute."""

import logging

import pytest
import respx
from pydantic import ValidationError
from sqlalchemy import Engine, select
from sqlalchemy.orm import sessionmaker

from move.backup.gate import MaintenanceGate
from move.config import MAX_USERNAME_LENGTH, Settings
from move.db.models import Account, SyncRun
from move.db.queries.accounts import create_account
from move.db.queries.sync_runs import start_run
from move.importer import runner
from move.osm.surface_lookup import surface_job
from move.worker import (
    BACKUP_JOB_ID,
    DFA_JOB_ID,
    METRICS_JOB_ID,
    SURFACE_JOB_ID,
    SYNC_JOB_ID,
    THRESHOLDS_JOB_ID,
    SkippedCheckFilter,
    build_scheduler,
    main,
    parse_arguments,
    surface_job_for,
)
from tests.sync_helpers import TEST_ENCRYPTION_KEY, WORKOUTS_URL, mock_fit_downloads, workout_list


def test_settings_are_read_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MOVE_SYNC_INTERVAL_MINUTES", "30")
    monkeypatch.setenv("MOVE_ENCRYPTION_KEY", "not-a-real-key")
    settings = Settings(_env_file=None)
    assert settings.sync_interval_minutes == 30
    assert "not-a-real-key" not in repr(settings)


def test_an_admin_name_longer_than_a_username_column_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MOVE_ADMIN_USERNAME", "b" * (MAX_USERNAME_LENGTH + 1))
    with pytest.raises(ValidationError, match="admin_username"):
        Settings(_env_file=None)


def test_settings_have_safe_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MOVE_API_REQUESTS_PER_SECOND", raising=False)
    monkeypatch.setenv("MOVE_ENCRYPTION_KEY", "")  # an empty line in .env means "not set"
    settings = Settings(_env_file=None)
    assert settings.api_requests_per_second == 1.0
    assert settings.encryption_key is None


def test_scheduler_checks_every_minute_and_never_runs_twice_at_once() -> None:
    scheduler = build_scheduler()
    for job_id in (SYNC_JOB_ID, METRICS_JOB_ID, DFA_JOB_ID, THRESHOLDS_JOB_ID):
        job = scheduler.get_job(job_id)
        assert job.trigger.interval.total_seconds() == 60
        assert job.max_instances == 1


def test_scheduler_checks_for_back_ups_and_restores_every_fifteen_seconds() -> None:
    job = build_scheduler().get_job(BACKUP_JOB_ID)
    assert job.trigger.interval.total_seconds() == 15
    assert job.max_instances == 1


def test_scheduler_looks_up_surfaces_every_two_minutes() -> None:
    job = build_scheduler().get_job(SURFACE_JOB_ID)
    assert job.trigger.interval.total_seconds() == 120
    assert job.max_instances == 1


@respx.mock
def test_surface_lookup_is_off_unless_asked_for(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MOVE_SURFACE_LOOKUP", raising=False)
    settings = Settings(_env_file=None)
    monkeypatch.setattr("move.osm.surface_lookup.get_settings", lambda: settings)
    surface_job()  # respx refuses every request, and no database is needed
    assert not settings.surface_lookup and settings.overpass_url.startswith("https://")


def test_the_surface_job_stops_when_a_restore_waits(monkeypatch: pytest.MonkeyPatch) -> None:
    gate, asked = MaintenanceGate(), []
    monkeypatch.setattr("move.worker.surface_job", lambda stop: asked.append(stop()))
    job = surface_job_for(gate)
    job()
    gate._in_maintenance = True  # as maintenance() does while it waits for running jobs
    job()
    assert asked == [False, True]


def test_backup_settings_default_to_the_container_folder_and_no_auto_restore() -> None:
    settings = Settings(_env_file=None)
    assert str(settings.backup_dir) == "/data/backup"
    assert settings.auto_restore is False


def test_skip_notice_of_the_scheduler_is_hidden() -> None:
    notice = 'Execution of job "x" skipped: maximum number of running instances reached (1)'
    record = logging.makeLogRecord({"msg": notice})
    assert SkippedCheckFilter().filter(record) is False


def test_one_off_commands_leave_a_running_restore_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    record = calls.append
    monkeypatch.setattr("move.worker.recover_interrupted_restore", lambda _: record("restore"))
    monkeypatch.setattr("move.worker.sync_all_now", lambda: record("sync"))
    monkeypatch.setattr("move.worker.compute_metrics_job", lambda: record("metrics"))
    monkeypatch.setattr("move.worker.compute_dfa_job", lambda: record("dfa"))
    monkeypatch.setattr("move.worker.thresholds_job", lambda: record("thresholds"))
    assert parse_arguments(["--sync-now"]).sync_now is True
    main(["--sync-now"])
    assert calls == ["sync", "metrics", "dfa", "thresholds"]
    main(["--compute-metrics"])
    assert calls[-3:] == ["metrics", "dfa", "thresholds"] and "restore" not in calls


@pytest.fixture
def committed_session_factory(engine: Engine, monkeypatch, tmp_path) -> sessionmaker:
    """Let the runner use the test database and a temporary rawdata folder."""
    factory = sessionmaker(bind=engine)
    settings = Settings(_env_file=None, rawdata_dir=tmp_path, api_requests_per_second=1000)
    monkeypatch.setattr(runner, "get_session_factory", lambda: factory)
    monkeypatch.setattr(runner, "get_settings", lambda: settings)
    monkeypatch.setattr("move.security.encryption.configured_key", lambda: TEST_ENCRYPTION_KEY)
    return factory


@pytest.mark.integration
@respx.mock
def test_sync_all_now_synchronises_every_active_account(committed_session_factory) -> None:
    respx.get(WORKOUTS_URL).respond(json=workout_list())
    mock_fit_downloads(respx.mock)
    with committed_session_factory() as session:
        account_id = create_account(session, "Worker", "fake-key").id
        session.commit()
    try:
        runner.sync_all_now()
        with committed_session_factory() as session:
            run = session.scalar(select(SyncRun).where(SyncRun.account_id == account_id))
            assert (run.status, run.new_count) == ("succeeded", 3)
    finally:
        delete_account_by_id(committed_session_factory, account_id)


def delete_account_by_id(factory: sessionmaker, account_id: int) -> None:
    """Remove the committed test account again, with its workouts."""
    with factory() as session:
        session.delete(session.get(Account, account_id))
        session.commit()


@pytest.mark.integration
def test_a_second_process_neither_synchronises_nor_fails_running_runs(
    committed_session_factory,
) -> None:
    with committed_session_factory() as session:
        account_id = create_account(session, "Bezet", "fake-key").id
        start_run(session, account_id)
        session.commit()
    try:
        with runner.sync_lock() as acquired:
            assert acquired
            assert runner.sync_due_accounts() is False
            runner.recover_interrupted_runs()
        with committed_session_factory() as session:
            status = session.scalar(select(SyncRun.status).where(SyncRun.account_id == account_id))
            assert status == "running"
    finally:
        delete_account_by_id(committed_session_factory, account_id)
