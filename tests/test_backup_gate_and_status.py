"""The maintenance gate pauses jobs during a restore; the restore status survives on disk."""

import threading
from datetime import UTC, datetime
from pathlib import Path

import pytest

from move.backup.gate import MaintenanceGate, MaintenanceTimeoutError
from move.backup.status import FAILED, REQUESTED, RestoreStatus, read_status, write_status

WAIT_S = 5


def test_jobs_are_skipped_during_maintenance() -> None:
    gate = MaintenanceGate()
    calls: list[str] = []
    job = gate.guarded(lambda: calls.append("ran"))
    with gate.maintenance():
        job()
    job()
    assert calls == ["ran"]


def test_maintenance_waits_until_running_jobs_are_done() -> None:
    gate = MaintenanceGate()
    assert gate.try_enter()
    entered = threading.Event()

    def maintain() -> None:
        with gate.maintenance():
            entered.set()

    worker = threading.Thread(target=maintain)
    worker.start()
    assert not entered.wait(0.2)  # a job is still running
    assert not gate.try_enter()  # and no new job may start
    gate.leave()
    assert entered.wait(WAIT_S)
    worker.join(WAIT_S)
    assert gate.try_enter()


def test_status_is_written_and_read_back(tmp_path: Path) -> None:
    moment = datetime(2026, 12, 10, tzinfo=UTC)
    status = RestoreStatus(REQUESTED, "move-20261210-023000.dump", moment)
    write_status(tmp_path, status)
    assert read_status(tmp_path) == status
    assert status.active
    assert not RestoreStatus(FAILED, "x", status.updated_at).active
    assert [path.name for path in tmp_path.iterdir()] == ["restore-status.json"]


def test_missing_or_damaged_status_reads_as_none(tmp_path: Path) -> None:
    assert read_status(tmp_path) is None
    (tmp_path / "restore-status.json").write_text("{not json")
    assert read_status(tmp_path) is None


def test_maintenance_gives_up_after_its_timeout_and_reopens_the_gate() -> None:
    gate = MaintenanceGate()
    assert gate.try_enter()
    with pytest.raises(MaintenanceTimeoutError), gate.maintenance(timeout_s=0.05):
        pytest.fail("maintenance may not start while the job runs")
    assert gate.try_enter()
