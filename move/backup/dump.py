"""Make a back-up with pg_dump and remove back-ups that are no longer needed."""

import logging
from datetime import datetime
from pathlib import Path

from move.backup.files import (
    PARTIAL_SUFFIX,
    Backup,
    backup_name,
    backups_to_delete,
    creation_time,
    list_backups,
    partial_files,
)
from move.backup.pg_tools import dump_command, run_tool, target_from_url

BYTES_PER_MB = 1024 * 1024
# Only the owner may read a dump: it holds password hashes and the encrypted session keys.
BACKUP_FILE_MODE = 0o600
logger = logging.getLogger(__name__)


def make_backup(database_url: str, directory: Path, now: datetime) -> Backup:
    """Dump the database to a temporary file and rename it once the dump is complete."""
    directory.mkdir(parents=True, exist_ok=True)
    final_path = directory / backup_name(now)
    partial_path = final_path.with_name(final_path.name + PARTIAL_SUFFIX)
    target = target_from_url(database_url)
    partial_path.touch(mode=BACKUP_FILE_MODE)  # pg_dump keeps the mode of an existing file
    partial_path.chmod(BACKUP_FILE_MODE)  # touch() leaves the mode of a leftover file
    try:
        run_tool(dump_command(target, partial_path), target)
    except Exception:
        partial_path.unlink(missing_ok=True)
        raise
    partial_path.rename(final_path)
    backup = Backup(final_path, creation_time(final_path.name), final_path.stat().st_size)
    logger.info("Back-up made: %s (%.1f MB)", backup.name, backup.size_bytes / BYTES_PER_MB)
    return backup


def prune_backups(directory: Path, now: datetime) -> None:
    """Delete back-ups older than two days (keeping the two newest) and unfinished dumps."""
    for backup in backups_to_delete(list_backups(directory), now):
        backup.path.unlink(missing_ok=True)
        logger.info("Old back-up deleted: %s", backup.name)
    for path in partial_files(directory):
        path.unlink(missing_ok=True)
        logger.info("Unfinished back-up deleted: %s", path.name)
