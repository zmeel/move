"""Create, drop and swap whole databases, for restoring a back-up without risk.

A back-up is restored into a new database first. Only when that worked is the new database
given the name of the live one; the old one is dropped afterwards. A failed restore therefore
never touches the live database.
"""

import logging
import time

from sqlalchemy import Connection, Engine, create_engine, text
from sqlalchemy.engine import URL, make_url

MAINTENANCE_DATABASE = "postgres"
PREVIOUS_SUFFIX = "_previous"
RENAME_ATTEMPTS = 20
RENAME_RETRY_S = 0.5
TERMINATE_OTHERS = text(
    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
    "WHERE datname = :name AND pid <> pg_backend_pid()"
)

logger = logging.getLogger(__name__)


def maintenance_engine(url: str | URL) -> Engine:
    """An engine on the 'postgres' database; CREATE and DROP DATABASE need autocommit."""
    maintenance_url = make_url(url).set(database=MAINTENANCE_DATABASE)
    return create_engine(maintenance_url, isolation_level="AUTOCOMMIT")


def quoted(connection: Connection, name: str) -> str:
    """A database name as a safely quoted SQL identifier."""
    return connection.dialect.identifier_preparer.quote_identifier(name)


def drop_database(engine: Engine, name: str) -> None:
    """Drop the database if it exists, closing any connections to it."""
    with engine.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {quoted(connection, name)} WITH (FORCE)"))


def create_empty_database(engine: Engine, name: str) -> None:
    """Create an empty database from template0 (without PostGIS: the back-up brings it along)."""
    drop_database(engine, name)
    with engine.connect() as connection:
        connection.execute(text(f"CREATE DATABASE {quoted(connection, name)} TEMPLATE template0"))


def set_connections_allowed(connection: Connection, name: str, allowed: bool) -> None:
    """Allow or refuse new connections to a database."""
    value = "true" if allowed else "false"
    connection.execute(text(f"ALTER DATABASE {quoted(connection, name)} ALLOW_CONNECTIONS {value}"))


def rename_database(connection: Connection, old_name: str, new_name: str) -> None:
    """Rename a database; retry while closed connections are still shutting down."""
    old_quoted, new_quoted = quoted(connection, old_name), quoted(connection, new_name)
    statement = f"ALTER DATABASE {old_quoted} RENAME TO {new_quoted}"
    for attempt in range(1, RENAME_ATTEMPTS + 1):
        connection.execute(TERMINATE_OTHERS, {"name": old_name})
        try:
            connection.execute(text(statement))
            return
        except Exception:
            if attempt == RENAME_ATTEMPTS:
                raise
            time.sleep(RENAME_RETRY_S)


def move_live_aside(connection: Connection, live_name: str, previous_name: str) -> None:
    """Close the live database for the app and rename it; reopen it when that fails."""
    set_connections_allowed(connection, live_name, False)
    try:
        rename_database(connection, live_name, previous_name)
    except Exception:
        set_connections_allowed(connection, live_name, True)
        raise


def put_back(connection: Connection, previous_name: str, live_name: str) -> None:
    """Give the old live database its name back and let the app connect to it again."""
    rename_database(connection, previous_name, live_name)
    set_connections_allowed(connection, live_name, True)


def swap_in_database(engine: Engine, live_name: str, new_name: str) -> None:
    """Give the new database the live name and drop the old live database.

    If the second rename fails, the old database gets its name back: there is always a
    database under the live name.
    """
    previous_name = live_name + PREVIOUS_SUFFIX
    drop_database(engine, previous_name)
    with engine.connect() as connection:
        move_live_aside(connection, live_name, previous_name)
        try:
            rename_database(connection, new_name, live_name)
        except Exception:
            put_back(connection, previous_name, live_name)
            raise
    drop_database(engine, previous_name)
    logger.info("Database %s replaced by the restored back-up", live_name)
