"""Wait until the database accepts connections. Runs at start-up, before the migrations.

Usage:
    python -m move.db.wait [--timeout-s 300]

Without this, the app would crash and restart while PostgreSQL is still starting, which
can take minutes on a NAS the first time (PostGIS is installed during initialisation).
"""

import argparse
import logging
import sys
import time
from collections.abc import Callable

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import OperationalError

from move.config import get_settings

DEFAULT_TIMEOUT_S = 300
RETRY_INTERVAL_S = 2
CONNECT_TIMEOUT_S = 5

logger = logging.getLogger("move.db.wait")


def database_is_reachable(engine: Engine) -> bool:
    """Return whether the database answers a simple query."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except OperationalError:
        return False
    return True


def wait_for_database(
    engine: Engine,
    timeout_s: float,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> bool:
    """Try to reach the database until it answers or the timeout passes; return success."""
    deadline = clock() + timeout_s
    while not database_is_reachable(engine):
        if clock() >= deadline:
            return False
        logger.info("Database not reachable yet, trying again in %s s", RETRY_INTERVAL_S)
        sleep(RETRY_INTERVAL_S)
    return True


def parse_arguments(argv: list[str] | None = None) -> argparse.Namespace:
    """Read the command-line arguments."""
    parser = argparse.ArgumentParser(description="Wait until the database is reachable")
    parser.add_argument("--timeout-s", type=float, default=DEFAULT_TIMEOUT_S)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    """Wait for the database; exit with an error if it does not answer in time."""
    arguments = parse_arguments(argv)
    logging.basicConfig(level=get_settings().log_level)
    connect_args = {"connect_timeout": CONNECT_TIMEOUT_S}
    engine = create_engine(get_settings().database_url, connect_args=connect_args)
    if not wait_for_database(engine, arguments.timeout_s):
        sys.exit(f"Database not reachable after {arguments.timeout_s:.0f} s")
    logger.info("Database is reachable")


if __name__ == "__main__":
    main()
