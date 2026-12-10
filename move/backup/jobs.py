"""The worker's back-up job: carry out a requested restore, else make the nightly back-up."""

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from move.backup.dump import make_backup, prune_backups
from move.backup.files import backup_due, find_backup, list_backups
from move.backup.gate import MaintenanceGate, MaintenanceTimeoutError
from move.backup.pg_tools import MAX_ERROR_LENGTH
from move.backup.restore import restore_database
from move.backup.status import (
    DONE,
    FAILED,
    REQUESTED,
    RUNNING,
    WAITING,
    RestoreStatus,
    read_status,
    write_status,
)
from move.config import Settings, get_settings
from move.db.queries.database_state import database_has_workouts
from move.db.session import get_engine
from move.importer.runner import recover_interrupted_runs

RETRY_AFTER_FAILURE = timedelta(hours=1)
JOBS_TIMEOUT_S = 30 * 60  # how long a restore waits for a running synchronisation
INTERRUPTED_MESSAGE = "Onderbroken: de worker stopte tijdens het terugzetten."
JOBS_STILL_RUNNING_MESSAGE = (
    "De synchronisatie of berekening liep na 30 minuten nog. Probeer het later opnieuw."
)
logger = logging.getLogger(__name__)


def utc_now() -> datetime:
    """The current time in UTC."""
    return datetime.now(UTC)


def set_state(settings: Settings, backup_name: str, state: str, message: str = "") -> None:
    """Store the restore status for the settings page."""
    write_status(settings.backup_dir, RestoreStatus(state, backup_name, utc_now(), message))


def make_nightly_backup(settings: Settings, now: datetime) -> bool:
    """Make and prune back-ups; skip an empty database, so it never pushes out good back-ups."""
    if not database_has_workouts(get_engine()):
        logger.warning("No back-up made: the database holds no workouts; older back-ups kept")
        return False
    try:
        make_backup(settings.database_url, settings.backup_dir, now)
    except Exception as error:
        logger.error("Back-up failed: %s", error)
        return False
    prune_backups(settings.backup_dir, now)
    return True


def restore_requested(settings: Settings, backup_name: str, gate: MaintenanceGate) -> None:
    """Pause sync and metrics, save the current database, and restore the chosen back-up."""
    backup = find_backup(settings.backup_dir, backup_name)
    if backup is None:
        return set_state(settings, backup_name, FAILED, "Deze back-up bestaat niet meer.")
    set_state(settings, backup_name, WAITING)
    try:
        with gate.maintenance(JOBS_TIMEOUT_S):
            set_state(settings, backup_name, RUNNING)
            logger.warning("Restoring back-up %s", backup_name)
            safety = make_backup(settings.database_url, settings.backup_dir, utc_now())
            restore_database(settings.database_url, backup.path)
    except MaintenanceTimeoutError:
        return set_state(settings, backup_name, FAILED, JOBS_STILL_RUNNING_MESSAGE)
    except Exception as error:
        logger.error("Restoring back-up %s failed: %s", backup_name, error)
        set_state(settings, backup_name, FAILED, str(error)[:MAX_ERROR_LENGTH])
        return
    finish_restore(settings, backup_name, safety.name)


def finish_restore(settings: Settings, backup_name: str, safety_name: str) -> None:
    """Mark runs the restored database still shows as running as failed, and report success."""
    recover_interrupted_runs()
    logger.warning("Back-up %s restored; the previous database is in %s", backup_name, safety_name)
    set_state(settings, backup_name, DONE, f"De database van daarvoor staat in {safety_name}.")


def recover_interrupted_restore(settings: Settings) -> None:
    """Mark a restore that a stopped worker left running as failed."""
    status = read_status(settings.backup_dir)
    if status is not None and status.state in (WAITING, RUNNING):
        set_state(settings, status.backup_name, FAILED, INTERRUPTED_MESSAGE)


class BackupJob:
    """Runs every few seconds; a failed nightly back-up is retried after an hour."""

    def __init__(self, gate: MaintenanceGate, clock: Callable[[], datetime] = utc_now) -> None:
        self.gate = gate
        self.clock = clock
        self.retry_after: datetime | None = None

    def __call__(self) -> None:
        """Restore a requested back-up, or make the nightly back-up when it is due."""
        settings = get_settings()
        status = read_status(settings.backup_dir)
        if status is not None and status.state == REQUESTED:
            restore_requested(settings, status.backup_name, self.gate)
        else:
            self.nightly_backup(settings)

    def nightly_backup(self, settings: Settings) -> None:
        """Make a back-up when none was made since the last 03:30 local time."""
        now = self.clock()
        if self.retry_after is not None and now < self.retry_after:
            return
        backups = list_backups(settings.backup_dir)
        newest = backups[0].created_at if backups else None
        if backup_due(newest, now, ZoneInfo(settings.display_timezone)):
            succeeded = make_nightly_backup(settings, now)
            self.retry_after = None if succeeded else now + RETRY_AFTER_FAILURE
