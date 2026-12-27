"""Run pg_dump and pg_restore against Move's database.

The password goes to the tools in the environment variable PGPASSWORD, never on the command
line (which other processes can read) and never in a log message.
"""

import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy.engine import URL, make_url

DEFAULT_PORT = 5432
MAX_ERROR_LENGTH = 500
TOOL_TIMEOUT_S = 3 * 3600  # a dump or restore of years of one-second samples takes minutes


class BackupError(RuntimeError):
    """pg_dump or pg_restore failed; the message is the tool's own error output."""


@dataclass(frozen=True)
class DatabaseTarget:
    """Where a database lives and how to log in; the password is kept out of repr()."""

    host: str
    port: int
    username: str
    database: str
    password: str = field(default="", repr=False)


def target_from_url(url: str | URL, database: str | None = None) -> DatabaseTarget:
    """The connection details of a SQLAlchemy URL, optionally for another database."""
    parsed = make_url(url)
    return DatabaseTarget(
        host=parsed.host or "localhost",
        port=parsed.port or DEFAULT_PORT,
        username=parsed.username or "",
        database=database or parsed.database or "",
        password=parsed.password or "",
    )


def connection_arguments(target: DatabaseTarget) -> list[str]:
    """Host, port, user and database for the PostgreSQL command-line tools."""
    return [
        f"--host={target.host}",
        f"--port={target.port}",
        f"--username={target.username}",
        f"--dbname={target.database}",
        "--no-password",
    ]


def dump_command(target: DatabaseTarget, output_file: Path) -> list[str]:
    """pg_dump in the compressed custom format, which pg_restore can read selectively."""
    options = ["--format=custom", "--compress=zstd:3"]  # much faster than gzip, and no larger
    return ["pg_dump", *options, f"--file={output_file}", *connection_arguments(target)]


def restore_command(target: DatabaseTarget, backup_file: Path) -> list[str]:
    """pg_restore into an empty database; stop at the first error instead of half a restore."""
    options = ["--no-owner", "--no-privileges", "--exit-on-error"]
    return ["pg_restore", *options, *connection_arguments(target), str(backup_file)]


def run_tool(command: list[str], target: DatabaseTarget) -> None:
    """Run a PostgreSQL tool; raise BackupError with its error output when it fails."""
    environment = os.environ | {"PGPASSWORD": target.password}
    try:
        result = subprocess.run(
            command,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
            timeout=TOOL_TIMEOUT_S,
        )
    except FileNotFoundError as error:
        raise BackupError(f"{command[0]} is not installed") from error
    except subprocess.TimeoutExpired as error:
        raise BackupError(f"{command[0]} took longer than {TOOL_TIMEOUT_S} s") from error
    if result.returncode != 0:
        message = " ".join(result.stderr.split())[:MAX_ERROR_LENGTH]
        raise BackupError(f"{command[0]} failed: {message or result.returncode}")
