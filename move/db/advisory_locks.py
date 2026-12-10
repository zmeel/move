"""PostgreSQL advisory locks that keep worker processes and the web app out of each other's way.

- The sync lock is held by the one process that synchronises; a second process (the worker
  command next to the running worker) skips instead of calling Sports Tracker twice as often.
- The metrics lock is taken shared while metrics are calculated and exclusively while they are
  deleted, so a calculation never stores values that were just declared outdated.
- The plan days lock (one per plan) is taken before day positions are read and changed, so
  two people adding or moving days at once never give two days the same position.
"""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

SYNC_LOCK_KEY = 7_316_001
METRICS_LOCK_KEY = 7_316_002
PLAN_DAYS_LOCK_CLASS = 7_316  # with the plan id as second key: one lock per plan


@contextmanager
def process_lock(engine: Engine, key: int) -> Iterator[bool]:
    """Hold a session-level lock on its own connection; yields False when another holds it."""
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        acquired = bool(connection.scalar(select(func.pg_try_advisory_lock(key))))
        try:
            yield acquired
        finally:
            if acquired:
                connection.scalar(select(func.pg_advisory_unlock(key)))


def lock_metrics_for_reading(session: Session) -> None:
    """Until the transaction ends, metrics cannot be deleted by others (shared lock)."""
    session.execute(select(func.pg_advisory_xact_lock_shared(METRICS_LOCK_KEY)))


def lock_metrics_for_clearing(session: Session) -> None:
    """Wait for running calculations; take this before changing rows they read."""
    session.execute(select(func.pg_advisory_xact_lock(METRICS_LOCK_KEY)))


def lock_plan_days(session: Session, plan_id: int) -> None:
    """Until the transaction ends, no one else changes the day positions of this plan."""
    session.execute(select(func.pg_advisory_xact_lock(PLAN_DAYS_LOCK_CLASS, plan_id)))
