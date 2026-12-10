"""Run one SQL statement typed by the admin on the settings page.

The statement gets a connection of its own, which is thrown away afterwards: whatever it leaves
behind on the session (an advisory lock, a setting, LISTEN) cannot reach other requests. It
runs as a role without superuser rights (move.db.console_roles), with a time limit, and
read-only unless the admin allowed changes. A query is read through a server-side cursor, so
only the first 500 rows are ever fetched.
"""

from dataclasses import dataclass, field
from typing import Any

import psycopg
from sqlalchemy import Engine

from move.db.console_roles import READ_ROLE, WRITE_ROLE, ensure_console_roles

MAX_ROWS = 500
STATEMENT_TIMEOUT_MS = 30_000
ROW_COMMANDS = ("SELECT", "WITH", "VALUES", "TABLE")
CURSOR_NAME = "move_sql_field"
CURSOR_SAVEPOINT = "move_sql_field_cursor"


@dataclass(frozen=True)
class SqlResult:
    """Columns and rows of a query, the row count of a change (other commands), or the error."""

    columns: list[str] = field(default_factory=list)
    rows: list[tuple[Any, ...]] = field(default_factory=list)
    truncated: bool = False
    row_count: int = 0
    command: str = ""
    error: str | None = None


def command_of(statement: str) -> str:
    """The first word of the statement in capitals, such as SELECT or UPDATE."""
    words = statement.split()
    return words[0].upper() if words else ""


def query_rows(connection: psycopg.Connection, statement: str) -> tuple[list, list] | None:
    """Columns and the first 501 rows, through a server-side cursor so the rest is never read.

    None when PostgreSQL cannot declare a cursor for it (a WITH that changes data).
    """
    with connection.cursor() as cursor:
        cursor.execute(f"SAVEPOINT {CURSOR_SAVEPOINT}")
    try:
        with connection.cursor(name=CURSOR_NAME) as server_cursor:
            server_cursor.execute(statement)
            rows = server_cursor.fetchmany(MAX_ROWS + 1)
            return [column.name for column in server_cursor.description], rows
    except psycopg.errors.FeatureNotSupported:
        with connection.cursor() as cursor:
            cursor.execute(f"ROLLBACK TO SAVEPOINT {CURSOR_SAVEPOINT}")
        return None


def result_of(cursor: psycopg.Cursor, command: str) -> SqlResult:
    """At most 500 rows of what the cursor ran, or the number of rows a change touched."""
    if cursor.description is None:
        return SqlResult(row_count=max(cursor.rowcount, 0), command=command)
    rows = cursor.fetchmany(MAX_ROWS + 1)
    columns = [column.name for column in cursor.description]
    return SqlResult(columns, rows[:MAX_ROWS], len(rows) > MAX_ROWS, command=command)


def collect(connection: psycopg.Connection, statement: str) -> SqlResult:
    """Run the statement: a query through a server-side cursor, anything else directly."""
    command = command_of(statement)
    if command in ROW_COMMANDS and (found := query_rows(connection, statement)) is not None:
        columns, rows = found
        return SqlResult(columns, rows[:MAX_ROWS], len(rows) > MAX_ROWS, command=command)
    with connection.cursor() as cursor:
        cursor.execute(statement)
        return result_of(cursor, command)


def limit_transaction(cursor: psycopg.Cursor, allow_writes: bool) -> None:
    """A time limit, a role without superuser rights and, by default, read-only."""
    cursor.execute(f"SET LOCAL statement_timeout = {STATEMENT_TIMEOUT_MS}")
    if ensure_console_roles(cursor):
        cursor.execute(f"SET LOCAL ROLE {WRITE_ROLE if allow_writes else READ_ROLE}")
    if not allow_writes:
        cursor.execute("SET LOCAL transaction_read_only = on")


def run_on(connection: psycopg.Connection, statement: str, allow_writes: bool) -> SqlResult:
    """Run the statement in one transaction; commit only with allow_writes."""
    try:
        with connection.cursor() as cursor:
            limit_transaction(cursor, allow_writes)
        result = collect(connection, statement)
    except psycopg.Error as error:
        connection.rollback()
        return SqlResult(error=str(error).strip())
    if allow_writes:
        connection.commit()
    else:
        connection.rollback()
    return result


def run_sql(engine: Engine, statement: str, allow_writes: bool) -> SqlResult:
    """Run one statement on a fresh connection, which is closed for good afterwards."""
    connection = engine.connect()
    try:
        return run_on(connection.connection.driver_connection, statement, allow_writes)
    finally:
        connection.invalidate()
        connection.close()
