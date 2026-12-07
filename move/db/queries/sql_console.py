"""Run one SQL statement typed by the admin on the settings page.

The statement runs in a savepoint of the request's transaction, with a time limit. Without
"allow writes" the savepoint is read-only and always rolled back; with it, the caller commits.
"""

from dataclasses import dataclass, field
from typing import Any

import psycopg
from sqlalchemy.orm import Session

MAX_ROWS = 500
STATEMENT_TIMEOUT_MS = 30_000


@dataclass(frozen=True)
class SqlResult:
    """Columns and rows of a query, the row count of a change (other commands), or the error."""

    columns: list[str] = field(default_factory=list)
    rows: list[tuple[Any, ...]] = field(default_factory=list)
    truncated: bool = False
    row_count: int = 0
    command: str = ""
    error: str | None = None


def collect(cursor: psycopg.Cursor) -> SqlResult:
    """At most 500 rows of a query, or the number of rows a change touched."""
    command = (cursor.statusmessage or "").split(" ")[0]
    if cursor.description is None:
        return SqlResult(row_count=max(cursor.rowcount, 0), command=command)
    rows = cursor.fetchmany(MAX_ROWS + 1)
    columns = [column.name for column in cursor.description]
    return SqlResult(columns, rows[:MAX_ROWS], len(rows) > MAX_ROWS, command=command)


def limit_savepoint(cursor: psycopg.Cursor, allow_writes: bool) -> None:
    """Settings that last until the savepoint ends: a time limit and, by default, read-only."""
    cursor.execute(f"SET LOCAL statement_timeout = {STATEMENT_TIMEOUT_MS}")
    if not allow_writes:
        cursor.execute("SET LOCAL transaction_read_only = on")


def run_sql(session: Session, statement: str, allow_writes: bool) -> SqlResult:
    """Run one statement; a change stays only with allow_writes (the caller commits)."""
    savepoint = session.begin_nested()
    driver_connection = session.connection().connection.driver_connection
    try:
        with driver_connection.cursor() as cursor:
            limit_savepoint(cursor, allow_writes)
            cursor.execute(statement)
            result = collect(cursor)
    except psycopg.Error as error:
        savepoint.rollback()
        return SqlResult(error=str(error).strip())
    if allow_writes:
        savepoint.commit()
    else:
        savepoint.rollback()
    return result
