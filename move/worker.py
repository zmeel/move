"""Background worker: synchronises the accounts with Sports Tracker.

Every minute the worker checks which accounts are due: those the web app queued
("Nu synchroniseren") and those not synchronised for MOVE_SYNC_INTERVAL_MINUTES.

Usage:
    python -m move.worker              keep running and check every minute
    python -m move.worker --sync-now   synchronise all active accounts once and stop
"""

import argparse
import logging
from datetime import UTC, datetime

from apscheduler.schedulers.blocking import BlockingScheduler

from move.config import get_settings
from move.importer.runner import recover_interrupted_runs, sync_all_now, sync_due_accounts

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
SYNC_JOB_ID = "sync"
CHECK_INTERVAL_S = 60

logger = logging.getLogger("move.worker")


class SkippedCheckFilter(logging.Filter):
    """Hide APScheduler's warning that a check was skipped while a long sync is running."""

    def filter(self, record: logging.LogRecord) -> bool:
        return "maximum number of running instances" not in record.getMessage()


def build_scheduler(check_interval_s: int = CHECK_INTERVAL_S) -> BlockingScheduler:
    """Create a scheduler that checks for due accounts now and then every interval."""
    scheduler = BlockingScheduler(timezone="UTC")
    scheduler.add_job(
        sync_due_accounts,
        "interval",
        seconds=check_interval_s,
        next_run_time=datetime.now(UTC),
        id=SYNC_JOB_ID,
        max_instances=1,
        coalesce=True,
    )
    return scheduler


def parse_arguments(argv: list[str] | None = None) -> argparse.Namespace:
    """Read the command-line arguments."""
    parser = argparse.ArgumentParser(description="Move background worker")
    parser.add_argument("--sync-now", action="store_true", help="synchronise once and stop")
    return parser.parse_args(argv)


def configure_logging() -> None:
    """Log to standard output; APScheduler only reports problems, not every minute's check."""
    logging.basicConfig(level=get_settings().log_level, format=LOG_FORMAT)
    logging.getLogger("apscheduler").setLevel(logging.WARNING)
    logging.getLogger("apscheduler.scheduler").addFilter(SkippedCheckFilter())


def main(argv: list[str] | None = None) -> None:
    """Start the worker: either one synchronisation of all accounts, or the schedule."""
    arguments = parse_arguments(argv)
    configure_logging()
    recover_interrupted_runs()
    if arguments.sync_now:
        sync_all_now()
        return
    interval = get_settings().sync_interval_minutes
    logger.info("Worker started: accounts are synchronised every %s minutes", interval)
    build_scheduler().start()


if __name__ == "__main__":
    main()
