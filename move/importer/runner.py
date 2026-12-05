"""Run synchronisations for the worker: one database session per account, errors contained."""

import logging
from datetime import UTC, datetime, timedelta

from move.config import get_settings
from move.db.models import SyncRun
from move.db.queries.sync_runs import accounts_due, fail_interrupted_runs, queue_active_accounts
from move.db.session import get_session_factory
from move.importer.sync import sync_account
from move.metrics.settings import sync_interval_minutes
from move.sportstracker.client import SportsTrackerClient

logger = logging.getLogger(__name__)


def build_client(session_key: str) -> SportsTrackerClient:
    """Create a Sports Tracker client with the configured rate limit."""
    return SportsTrackerClient(session_key, get_settings().api_requests_per_second)


def recover_interrupted_runs() -> None:
    """Mark runs that a stopped worker left 'running' as failed."""
    with get_session_factory()() as session:
        interrupted = fail_interrupted_runs(session)
        session.commit()
    if interrupted:
        logger.warning("Marked %s interrupted synchronisation(s) as failed", interrupted)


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


def sync_due_accounts() -> None:
    """Synchronise every account that is queued or whose interval (settings screen) has passed."""
    with get_session_factory()() as session:
        interval = timedelta(minutes=sync_interval_minutes(session))
        due = accounts_due(session, datetime.now(UTC), interval)
    for account_id in due:
        sync_one_account(account_id)


def sync_all_now() -> None:
    """Queue every active account and synchronise them straight away."""
    with get_session_factory()() as session:
        queued = queue_active_accounts(session)
        session.commit()
    logger.info("Queued %s account(s)", queued)
    sync_due_accounts()
