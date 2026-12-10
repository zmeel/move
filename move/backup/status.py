"""The restore status, kept as a small JSON file in the back-up folder.

The web app writes a request there and the worker carries it out. A file and not a table:
restoring replaces the whole database, a status row included.
"""

import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

STATUS_FILE = "restore-status.json"
REQUESTED = "requested"
WAITING = "waiting"  # for a running synchronisation or calculation to finish
RUNNING = "running"
DONE = "done"
FAILED = "failed"
ACTIVE_STATES = (REQUESTED, WAITING, RUNNING)


@dataclass(frozen=True)
class RestoreStatus:
    """The last restore: which back-up, how far it got, and a message for the settings page."""

    state: str
    backup_name: str
    updated_at: datetime
    message: str = ""

    @property
    def active(self) -> bool:
        """True while the restore is waiting or running."""
        return self.state in ACTIVE_STATES


def write_status(directory: Path, status: RestoreStatus) -> None:
    """Store the status; written to a temporary file and renamed, so it is never half-written."""
    data = asdict(status) | {"updated_at": status.updated_at.isoformat()}
    temporary = directory / f"{STATUS_FILE}.tmp"
    temporary.write_text(json.dumps(data), encoding="utf-8")
    os.replace(temporary, directory / STATUS_FILE)


def read_status(directory: Path) -> RestoreStatus | None:
    """The stored status, or None when there is none (or it cannot be read)."""
    try:
        data = json.loads((directory / STATUS_FILE).read_text(encoding="utf-8"))
        data["updated_at"] = datetime.fromisoformat(data["updated_at"])
        return RestoreStatus(**data)
    except (OSError, ValueError, TypeError, KeyError):
        return None
