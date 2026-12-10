"""The worker's back-up job: nightly back-up, retry after failure, and a requested restore."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from move.backup import jobs
from move.backup.files import Backup, backup_name
from move.backup.gate import MaintenanceGate
from move.backup.pg_tools import BackupError
from move.backup.status import (
    DONE,
    FAILED,
    REQUESTED,
    RUNNING,
    RestoreStatus,
    read_status,
    write_status,
)
from move.config import Settings

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
CHOSEN = "move-20261209-023000.dump"


@pytest.fixture
def settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    """Settings with the back-up folder in a temporary directory."""
    test_settings = Settings(_env_file=None, backup_dir=tmp_path)
    monkeypatch.setattr(jobs, "get_settings", lambda: test_settings)
    monkeypatch.setattr(jobs, "get_engine", lambda: None)
    monkeypatch.setattr(jobs, "recover_interrupted_runs", lambda: None)
    return test_settings


def record_nightly(monkeypatch: pytest.MonkeyPatch, succeeds: bool) -> list[datetime]:
    """Replace the nightly back-up by a recorder that succeeds or fails."""
    calls: list[datetime] = []

    def nightly(_settings: Settings, now: datetime) -> bool:
        calls.append(now)
        return succeeds

    monkeypatch.setattr(jobs, "make_nightly_backup", nightly)
    return calls


def test_nightly_back_up_is_made_when_due(settings, monkeypatch) -> None:
    calls = record_nightly(monkeypatch, succeeds=True)
    jobs.BackupJob(MaintenanceGate(), clock=lambda: NOW)()
    assert calls == [NOW]


def test_no_back_up_when_one_was_made_since_half_past_three(settings, monkeypatch) -> None:
    calls = record_nightly(monkeypatch, succeeds=True)
    (settings.backup_dir / backup_name(NOW - timedelta(hours=1))).write_bytes(b"x")
    jobs.BackupJob(MaintenanceGate(), clock=lambda: NOW)()
    assert calls == []


def test_failed_back_up_is_retried_after_an_hour(settings, monkeypatch) -> None:
    calls = record_nightly(monkeypatch, succeeds=False)
    moments = iter([NOW, NOW + timedelta(minutes=30), NOW + timedelta(minutes=61)])
    job = jobs.BackupJob(MaintenanceGate(), clock=lambda: next(moments))
    for _ in range(3):
        job()
    assert calls == [NOW, NOW + timedelta(minutes=61)]


def test_empty_database_gets_no_back_up(settings, monkeypatch) -> None:
    monkeypatch.setattr(jobs, "database_has_workouts", lambda _engine: False)
    monkeypatch.setattr(jobs, "make_backup", lambda *_args: pytest.fail("no back-up expected"))
    assert jobs.make_nightly_backup(settings, NOW) is False


def test_failed_dump_is_logged_and_reported(settings, monkeypatch, caplog) -> None:
    def failing_dump(*_args) -> None:
        raise BackupError("pg_dump failed: disk full")

    monkeypatch.setattr(jobs, "database_has_workouts", lambda _engine: True)
    monkeypatch.setattr(jobs, "make_backup", failing_dump)
    assert jobs.make_nightly_backup(settings, NOW) is False
    assert "disk full" in caplog.text


def request(settings: Settings) -> None:
    """Put a restore request for CHOSEN in the back-up folder, with the file present."""
    (settings.backup_dir / CHOSEN).write_bytes(b"dump")
    write_status(settings.backup_dir, RestoreStatus(REQUESTED, CHOSEN, NOW))


def fake_safety_backup(settings: Settings) -> Backup:
    """The safety back-up that the restore makes first."""
    return Backup(settings.backup_dir / backup_name(NOW), NOW, 1)


def test_requested_restore_saves_first_and_pauses_jobs(settings, monkeypatch) -> None:
    gate = MaintenanceGate()
    seen: list[tuple[str, bool]] = []
    monkeypatch.setattr(jobs, "make_backup", lambda *_args: fake_safety_backup(settings))
    monkeypatch.setattr(
        jobs, "restore_database", lambda _url, path: seen.append((path.name, gate.try_enter()))
    )
    request(settings)
    jobs.BackupJob(gate, clock=lambda: NOW)()
    status = read_status(settings.backup_dir)
    assert seen == [(CHOSEN, False)]  # restored while sync and metrics were paused
    assert status.state == DONE
    assert backup_name(NOW) in status.message


def test_failed_restore_is_reported(settings, monkeypatch) -> None:
    def failing_restore(*_args) -> None:
        raise BackupError("pg_restore failed: invalid input")

    monkeypatch.setattr(jobs, "make_backup", lambda *_args: fake_safety_backup(settings))
    monkeypatch.setattr(jobs, "restore_database", failing_restore)
    request(settings)
    jobs.BackupJob(MaintenanceGate(), clock=lambda: NOW)()
    status = read_status(settings.backup_dir)
    assert (status.state, status.message) == (FAILED, "pg_restore failed: invalid input")


def test_restore_of_a_vanished_back_up_fails(settings) -> None:
    write_status(settings.backup_dir, RestoreStatus(REQUESTED, CHOSEN, NOW))
    jobs.restore_requested(settings, CHOSEN, MaintenanceGate())
    assert read_status(settings.backup_dir).state == FAILED


def test_restore_left_running_by_a_stopped_worker_is_marked_failed(settings) -> None:
    write_status(settings.backup_dir, RestoreStatus(RUNNING, CHOSEN, NOW))
    jobs.recover_interrupted_restore(settings)
    status = read_status(settings.backup_dir)
    assert (status.state, status.message) == (FAILED, jobs.INTERRUPTED_MESSAGE)


def test_restore_gives_up_when_a_sync_keeps_running(settings, monkeypatch) -> None:
    gate = MaintenanceGate()
    assert gate.try_enter()  # a synchronisation is running and does not finish
    monkeypatch.setattr(jobs, "JOBS_TIMEOUT_S", 0.05)
    monkeypatch.setattr(jobs, "restore_database", lambda *_args: pytest.fail("no restore"))
    request(settings)
    jobs.BackupJob(gate, clock=lambda: NOW)()
    status = read_status(settings.backup_dir)
    assert (status.state, status.message) == (FAILED, jobs.JOBS_STILL_RUNNING_MESSAGE)
    gate.leave()
    assert gate.try_enter()  # the gate is open again
