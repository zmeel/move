"""The back-up section of the settings page: the back-ups, their age and the restore status."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from move.backup.files import Backup, list_backups
from move.backup.status import (
    DONE,
    FAILED,
    REQUESTED,
    RUNNING,
    WAITING,
    RestoreStatus,
    read_status,
)
from move.web.formatting import dutch_decimal

BYTES_PER_MB = 1024 * 1024
MAX_BACKUP_AGE = timedelta(hours=36)
STATE_LABELS = {
    REQUESTED: "Aangevraagd: de worker zet de back-up zo terug.",
    WAITING: "Wacht tot de lopende synchronisatie of berekening klaar is (hoogstens 30 minuten).",
    RUNNING: "Bezig met terugzetten. Synchronisatie en berekeningen wachten zolang.",
    DONE: "Teruggezet.",
    FAILED: "Terugzetten mislukt.",
}


@dataclass(frozen=True)
class BackupSection:
    """What the settings page shows about back-ups."""

    backups: list[Backup]
    too_old: bool
    restore_status: RestoreStatus | None

    @property
    def restore_busy(self) -> bool:
        """True while a restore waits or runs: then no new one can be requested."""
        return self.restore_status is not None and self.restore_status.active


def size_text(size_bytes: int) -> str:
    """A file size in MB with one decimal, e.g. '7,7 MB'."""
    return f"{dutch_decimal(size_bytes / BYTES_PER_MB, 1)} MB"


def state_label(status: RestoreStatus) -> str:
    """The restore state in Dutch."""
    return STATE_LABELS.get(status.state, status.state)


def backup_section(directory: Path, now: datetime) -> BackupSection:
    """The back-ups, newest first; too_old when the newest is missing or older than 36 hours."""
    backups = list_backups(directory)
    too_old = not backups or now - backups[0].created_at > MAX_BACKUP_AGE
    return BackupSection(backups, too_old, read_status(directory))
