"""Restore the newest back-up at start-up when the database is empty (MOVE_AUTO_RESTORE=true).

When the newest back-up cannot be restored, the next older one is tried.

Usage (the app runs it before the migrations):
    python -m move.backup.auto_restore

An empty database means Move never created its tables there, for example after the Docker
volume of the database was removed. A database with tables is never touched.
"""

import logging

from sqlalchemy import create_engine

from move.backup.files import Backup, list_backups
from move.backup.restore import restore_database
from move.config import Settings, get_settings
from move.db.queries.database_state import database_is_empty

logger = logging.getLogger("move.backup.auto_restore")


def backups_to_restore(settings: Settings) -> list[Backup]:
    """All back-ups, newest first, when the database is empty; else none."""
    engine = create_engine(settings.database_url)
    try:
        empty = database_is_empty(engine)
    finally:
        engine.dispose()
    if not empty:
        logger.info("Automatic restore: the database is not empty; nothing restored")
        return []
    backups = list_backups(settings.backup_dir)
    if not backups:
        logger.warning("Automatic restore: the database is empty and there is no back-up")
    return backups


def restore_first_that_works(settings: Settings, backups: list[Backup]) -> None:
    """Try the back-ups from new to old; raise the last error when none can be restored."""
    for index, backup in enumerate(backups):
        logger.warning("Automatic restore: restoring back-up %s", backup.name)
        try:
            restore_database(settings.database_url, backup.path)
        except Exception as error:
            logger.error("Automatic restore: back-up %s failed: %s", backup.name, error)
            if index == len(backups) - 1:
                raise
            continue
        logger.warning("Automatic restore: back-up %s restored", backup.name)
        return


def main() -> None:
    """Restore the newest usable back-up into an empty database; if none works, the app stops."""
    settings = get_settings()
    logging.basicConfig(level=settings.log_level)
    if settings.auto_restore:
        restore_first_that_works(settings, backups_to_restore(settings))


if __name__ == "__main__":
    main()
