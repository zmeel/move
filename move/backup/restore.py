"""Restore a back-up: into a new database first, then swap it in place of the live one.

If anything fails, the new database is dropped and the live database is left as it was.
The schema of the restored database is brought up to date with Alembic, because a back-up
may come from an older version of Move.
"""

import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy.engine import URL, make_url

from move.backup.pg_tools import (
    MAX_ERROR_LENGTH,
    BackupError,
    restore_command,
    run_tool,
    target_from_url,
)
from move.db.databases import (
    create_empty_database,
    drop_database,
    maintenance_engine,
    swap_in_database,
)

RESTORE_SUFFIX = "_restore"
ALEMBIC_TIMEOUT_S = 30 * 60
ALEMBIC_INI = Path("alembic.ini")  # the app and worker run from the folder that holds it


def upgrade_schema(database_url: URL, alembic_ini: Path = ALEMBIC_INI) -> None:
    """Run 'alembic upgrade head' on the database, in its own process (with its own logging)."""
    rendered_url = database_url.render_as_string(hide_password=False)
    environment = os.environ | {"MOVE_DATABASE_URL": rendered_url}
    command = [sys.executable, "-m", "alembic", "-c", str(alembic_ini), "upgrade", "head"]
    try:
        result = subprocess.run(
            command,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
            timeout=ALEMBIC_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired as error:
        raise BackupError(f"alembic upgrade took longer than {ALEMBIC_TIMEOUT_S} s") from error
    if result.returncode != 0:
        last_line = (result.stderr.strip().splitlines() or ["no output"])[-1]
        raise BackupError(f"alembic upgrade failed: {last_line[:MAX_ERROR_LENGTH]}")


def restore_database(database_url: str, backup_file: Path, alembic_ini: Path = ALEMBIC_INI) -> None:
    """Replace the database with the back-up; on failure the live database is untouched."""
    live_url = make_url(database_url)
    restore_url = live_url.set(database=f"{live_url.database}{RESTORE_SUFFIX}")
    engine = maintenance_engine(live_url)
    try:
        create_empty_database(engine, restore_url.database)
        target = target_from_url(restore_url)
        run_tool(restore_command(target, backup_file), target)
        upgrade_schema(restore_url, alembic_ini)
        swap_in_database(engine, live_url.database, restore_url.database)
    except Exception:
        drop_database(engine, restore_url.database)
        raise
    finally:
        engine.dispose()
