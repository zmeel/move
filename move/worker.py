"""Background worker: synchronises the accounts with Sports Tracker and calculates metrics.

Every minute the worker checks which accounts are due: those the web app queued
("Nu synchroniseren") and those not synchronised for the interval set on the settings
screen (default MOVE_SYNC_INTERVAL_MINUTES). A second job calculates the derived values
(TRIMP, zones, guideline minutes) of workouts that miss them, DFA alpha1 of workouts with
RR intervals and Suunto's ZoneSense thresholds from FIT files stored before Move read them.
A third job makes the nightly database back-up at 03:30 local time and restores a back-up
chosen on the settings screen; sync and these calculations pause while a back-up is restored.
A fourth job looks up the surface of plan routes in OpenStreetMap every two minutes, when
MOVE_SURFACE_LOOKUP is on (it is off by default).

Usage:
    python -m move.worker                    keep running and check every minute
    python -m move.worker --sync-now         synchronise all active accounts, calculate, stop
                                             (next to a running worker: whichever process gets
                                             the sync lock first does the synchronising)
    python -m move.worker --compute-metrics  calculate missing metrics and DFA once, stop
"""

import argparse
import logging
from collections.abc import Callable
from datetime import UTC, datetime

from apscheduler.schedulers.blocking import BlockingScheduler

from move.backup.gate import MaintenanceGate
from move.backup.jobs import BackupJob, recover_interrupted_restore
from move.config import get_settings
from move.importer.runner import sync_all_now, sync_due_accounts
from move.metrics.compute import compute_metrics_job
from move.metrics.dfa_job import compute_dfa_job
from move.metrics.thresholds_job import thresholds_job
from move.osm.surface_lookup import surface_job

LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
SYNC_JOB_ID = "sync"
METRICS_JOB_ID = "metrics"
DFA_JOB_ID = "dfa"
THRESHOLDS_JOB_ID = "thresholds"
BACKUP_JOB_ID = "backup"
SURFACE_JOB_ID = "surface"
CHECK_INTERVAL_S = 60
BACKUP_CHECK_INTERVAL_S = 15
SURFACE_CHECK_INTERVAL_S = 120  # a busy Overpass server gets some rest between tries

logger = logging.getLogger("move.worker")


class SkippedCheckFilter(logging.Filter):
    """Hide APScheduler's warning that a check was skipped while a long sync is running."""

    def filter(self, record: logging.LogRecord) -> bool:
        return "maximum number of running instances" not in record.getMessage()


def add_interval_job(scheduler: BlockingScheduler, job, job_id: str, interval_s: int) -> None:
    """Run the job now and every interval, never twice at the same time."""
    scheduler.add_job(
        job,
        "interval",
        seconds=interval_s,
        next_run_time=datetime.now(UTC),
        id=job_id,
        max_instances=1,
        coalesce=True,
    )


def surface_job_for(gate: MaintenanceGate) -> Callable[[], None]:
    """The surface job, stopping between days when a back-up waits to be restored."""

    def surface_job_until_maintenance() -> None:
        surface_job(gate.maintenance_waiting)

    return surface_job_until_maintenance


def build_scheduler(check_interval_s: int = CHECK_INTERVAL_S) -> BlockingScheduler:
    """Create a scheduler with the sync check, the metrics, back-up and surface jobs."""
    scheduler = BlockingScheduler(timezone="UTC")
    gate = MaintenanceGate()
    minute_jobs = (
        (sync_due_accounts, SYNC_JOB_ID),
        (compute_metrics_job, METRICS_JOB_ID),
        (compute_dfa_job, DFA_JOB_ID),
        (thresholds_job, THRESHOLDS_JOB_ID),
    )
    for job, job_id in minute_jobs:
        add_interval_job(scheduler, gate.guarded(job), job_id, check_interval_s)
    add_interval_job(scheduler, BackupJob(gate), BACKUP_JOB_ID, BACKUP_CHECK_INTERVAL_S)
    surface = gate.guarded(surface_job_for(gate))
    add_interval_job(scheduler, surface, SURFACE_JOB_ID, SURFACE_CHECK_INTERVAL_S)
    return scheduler


def parse_arguments(argv: list[str] | None = None) -> argparse.Namespace:
    """Read the command-line arguments."""
    parser = argparse.ArgumentParser(description="Move background worker")
    parser.add_argument("--sync-now", action="store_true", help="synchronise once and stop")
    parser.add_argument(
        "--compute-metrics",
        action="store_true",
        help="calculate missing metrics and DFA once and stop",
    )
    return parser.parse_args(argv)


def configure_logging() -> None:
    """Log to standard output; APScheduler only reports problems, not every minute's check."""
    logging.basicConfig(level=get_settings().log_level, format=LOG_FORMAT)
    logging.getLogger("apscheduler").setLevel(logging.WARNING)
    logging.getLogger("apscheduler.scheduler").addFilter(SkippedCheckFilter())


def run_calculations_once() -> None:
    """Calculate missing metrics and DFA alpha1, and read pending Suunto thresholds."""
    compute_metrics_job()
    compute_dfa_job()
    thresholds_job()


def main(argv: list[str] | None = None) -> None:
    """Start the worker: either one synchronisation of all accounts, or the schedule.

    The one-off commands may run next to the scheduling worker, so only the scheduler marks an
    interrupted restore as failed; interrupted runs are recovered by whoever holds the sync lock.
    """
    arguments = parse_arguments(argv)
    configure_logging()
    if arguments.sync_now or arguments.compute_metrics:
        if arguments.sync_now:
            sync_all_now()
        run_calculations_once()
        return
    recover_interrupted_restore(get_settings())
    logger.info(
        "Worker started: checking for due accounts and missing metrics every minute, "
        "back-up of the database daily at 03:30"
    )
    build_scheduler().start()


if __name__ == "__main__":
    main()
