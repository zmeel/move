"""Background worker: synchronises the accounts with Sports Tracker on a schedule.

Usage:
    python -m move.worker              run on a schedule (every MOVE_SYNC_INTERVAL_MINUTES)
    python -m move.worker --sync-now   synchronise once and stop
"""

import argparse
import logging

from apscheduler.schedulers.blocking import BlockingScheduler

from move.config import get_settings

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
SYNC_JOB_ID = "sync"

logger = logging.getLogger("move.worker")


def run_sync() -> None:
    """Synchronise every active account. The real work arrives in phase 2."""
    logger.info("Synchronisation is not implemented yet (phase 2).")


def build_scheduler(interval_minutes: int) -> BlockingScheduler:
    """Create a scheduler that runs the synchronisation every interval, never twice at once."""
    scheduler = BlockingScheduler(timezone="UTC")
    scheduler.add_job(
        run_sync,
        "interval",
        minutes=interval_minutes,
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


def main(argv: list[str] | None = None) -> None:
    """Start the worker: either one synchronisation, or the schedule."""
    arguments = parse_arguments(argv)
    settings = get_settings()
    logging.basicConfig(level=settings.log_level, format=LOG_FORMAT)
    if arguments.sync_now:
        run_sync()
        return
    logger.info("Worker started, synchronising every %s minutes", settings.sync_interval_minutes)
    build_scheduler(settings.sync_interval_minutes).start()


if __name__ == "__main__":
    main()
