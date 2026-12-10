"""Restore the newest back-up at start-up when the database is empty (MOVE_AUTO_RESTORE=true).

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


def backup_to_restore(settings: Settings) -> Backup | None:
    """The newest back-up when the database is empty and a back-up exists, else None."""
    engine = create_engine(settings.database_url)
    try:
        empty = database_is_empty(engine)
    finally:
        engine.dispose()
    if not empty:
        logger.info("Automatic restore: the database is not empty; nothing restored")
        return None
    backups = list_backups(settings.backup_dir)
    if not backups:
        logger.warning("Automatic restore: the database is empty and there is no back-up")
        return None
    return backups[0]


def main() -> None:
    """Restore the newest back-up into an empty database; an error stops the app's start."""
    settings = get_settings()
    logging.basicConfig(level=settings.log_level)
    if not settings.auto_restore:
        return
    backup = backup_to_restore(settings)
    if backup is None:
        return
    logger.warning("Automatic restore: the database is empty; restoring back-up %s", backup.name)
    restore_database(settings.database_url, backup.path)
    logger.warning("Automatic restore: back-up %s restored", backup.name)


if __name__ == "__main__":
    main()
