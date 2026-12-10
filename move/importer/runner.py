"""Run synchronisations for the worker: one database session per account, errors contained."""

import logging
from contextlib import AbstractContextManager
from datetime import UTC, datetime, timedelta

from move.config import get_settings
from move.db.advisory_locks import SYNC_LOCK_KEY, process_lock
from move.db.models import SyncRun
from move.db.queries.sync_runs import (
    accounts_due,
    delete_old_runs,
    fail_interrupted_runs,
    queue_active_accounts,
)
from move.db.session import get_session_factory
from move.importer.sync import sync_account
from move.metrics.settings import sync_interval_minutes
from move.sportstracker.client import SportsTrackerClient
from move.sportstracker.rate_limit import shared_rate_limiter

logger = logging.getLogger(__name__)


def build_client(session_key: str) -> SportsTrackerClient:
    """Create a Sports Tracker client that shares the process-wide rate limit."""
    limiter = shared_rate_limiter(get_settings().api_requests_per_second)
    return SportsTrackerClient(session_key, rate_limiter=limiter)


def sync_lock() -> AbstractContextManager[bool]:
    """The lock that lets one process at a time synchronise; yields False when it is taken."""
    return process_lock(get_session_factory().kw["bind"], SYNC_LOCK_KEY)


def fail_runs_left_running() -> None:
    """Mark runs left 'running' as failed and drop old runs; only safe under the sync lock."""
    with get_session_factory()() as session:
        interrupted = fail_interrupted_runs(session)
        delete_old_runs(session, datetime.now(UTC))
        session.commit()
    if interrupted:
        logger.warning("Marked %s interrupted synchronisation(s) as failed", interrupted)


def recover_interrupted_runs() -> None:
    """Mark runs that a stopped process left 'running' as failed, unless a sync is running."""
    with sync_lock() as acquired:
        if acquired:
            fail_runs_left_running()


def sync_one_account(account_id: int) -> None:
    """Synchronise one account; a crash is logged and does not stop the other accounts."""
    with get_session_factory()() as session:
        try:
            run = sync_account(session, account_id, build_client, get_settings().rawdata_dir)
        except Exception:
            logger.exception("Synchronisation of account %s crashed", account_id)
            return
        if run is not None:
            log_run(run)


def log_run(run: SyncRun) -> None:
    """Log the outcome of a synchronisation run."""
    counts = f"{run.new_count} new, {run.updated_count} updated, {run.error_count} errors"
    logger.info("Account %s: %s, %s", run.account_id, run.status, counts)


def sync_due_accounts() -> bool:
    """Synchronise every account that is queued or whose interval (settings screen) has passed.

    Returns False, without doing anything, when another process is synchronising already.
    """
    with sync_lock() as acquired:
        if not acquired:
            return False
        fail_runs_left_running()
        with get_session_factory()() as session:
            interval = timedelta(minutes=sync_interval_minutes(session))
            due = accounts_due(session, datetime.now(UTC), interval)
        for account_id in due:
            sync_one_account(account_id)
    return True


def sync_all_now() -> None:
    """Queue every active account and synchronise them straight away."""
    with get_session_factory()() as session:
        queued = queue_active_accounts(session)
        session.commit()
    logger.info("Queued %s account(s)", queued)
    if not sync_due_accounts():
        logger.warning("Another worker process is synchronising; it picks up the queued accounts")
