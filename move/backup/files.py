"""Back-up files in the back-up folder: names, listing, retention and when the next one is due.

A back-up is named after its creation time in UTC: move-20261210-023000.dump. While pg_dump
writes it, the file carries the extra suffix .partial, so an unfinished dump is never listed.
"""

import re
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

BACKUP_PREFIX = "move-"
BACKUP_SUFFIX = ".dump"
PARTIAL_SUFFIX = ".partial"
NAME_TIME_FORMAT = "%Y%m%d-%H%M%S"
NAME_PATTERN = re.compile(r"move-(\d{8}-\d{6})\.dump")
BACKUP_TIME_OF_DAY = time(3, 30)
KEEP_AT_LEAST = 2
MAX_AGE = timedelta(days=2)


@dataclass(frozen=True)
class Backup:
    """One finished back-up file."""

    path: Path
    created_at: datetime
    size_bytes: int

    @property
    def name(self) -> str:
        """The file name, which is also how the settings page refers to it."""
        return self.path.name


def backup_name(created_at: datetime) -> str:
    """The file name of a back-up made at this moment (stored in UTC)."""
    return f"{BACKUP_PREFIX}{created_at.astimezone(UTC).strftime(NAME_TIME_FORMAT)}{BACKUP_SUFFIX}"


def creation_time(name: str) -> datetime | None:
    """The creation time encoded in a back-up name, or None when the name is not a back-up."""
    match = NAME_PATTERN.fullmatch(name)
    if match is None:
        return None
    return datetime.strptime(match.group(1), NAME_TIME_FORMAT).replace(tzinfo=UTC)


def list_backups(directory: Path) -> list[Backup]:
    """All finished back-ups in the folder, newest first; an absent folder has none."""
    if not directory.is_dir():
        return []
    backups = []
    for path in directory.iterdir():
        created_at = creation_time(path.name)
        if created_at is not None and path.is_file():
            backups.append(Backup(path, created_at, path.stat().st_size))
    return sorted(backups, key=lambda backup: backup.created_at, reverse=True)


def find_backup(directory: Path, name: str) -> Backup | None:
    """The back-up with exactly this name, or None (also for names that try to leave the folder)."""
    return next((backup for backup in list_backups(directory) if backup.name == name), None)


def partial_files(directory: Path) -> list[Path]:
    """Unfinished dumps left behind by an interrupted back-up."""
    if not directory.is_dir():
        return []
    return [path for path in directory.iterdir() if path.name.endswith(PARTIAL_SUFFIX)]


def backups_to_delete(backups: list[Backup], now: datetime) -> list[Backup]:
    """Back-ups older than two days, but never one of the two newest."""
    newest_first = sorted(backups, key=lambda backup: backup.created_at, reverse=True)
    oldest_allowed = now - MAX_AGE
    return [backup for backup in newest_first[KEEP_AT_LEAST:] if backup.created_at < oldest_allowed]


def latest_backup_moment(now: datetime, zone: ZoneInfo) -> datetime:
    """The most recent 03:30 local time at or before now.

    03:30 exists once on every day in Europe/Amsterdam: the clock changes at 02:00 and 03:00.
    """
    local_now = now.astimezone(zone)
    day = local_now.date()
    if local_now.time() < BACKUP_TIME_OF_DAY:
        day -= timedelta(days=1)
    return datetime.combine(day, BACKUP_TIME_OF_DAY, tzinfo=zone)


def backup_due(newest: datetime | None, now: datetime, zone: ZoneInfo) -> bool:
    """A back-up is due when none was made since the last 03:30 (also after the worker was off)."""
    return newest is None or newest < latest_backup_moment(now, zone)
