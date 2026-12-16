"""Read Suunto's ZoneSense thresholds from the stored FIT files of workouts imported before.

New imports store them straight away (importer/workout_import.py); this worker job fills
workout_suunto_thresholds for older workouts from the rawdata folder, without calling
Sports Tracker. A workout whose file cannot be read is logged and skipped until a restart.
"""

import logging
from collections.abc import Callable
from pathlib import Path

from sqlalchemy.orm import Session

from move.config import get_settings
from move.db.queries import suunto_thresholds as queries
from move.db.session import get_session_factory
from move.importer.fit_parser import FitParseError, read_thresholds

BATCH_SIZE = 50
logger = logging.getLogger(__name__)
failed_workout_ids: set[int] = set()


def read_batch(session: Session, rows: list, rawdata_dir: Path) -> int:
    """Read the thresholds of a batch of workouts and store them. Returns the number stored."""
    stored = 0
    for workout_id, relative_path in rows:
        try:
            aerobic_bpm, anaerobic_bpm = read_thresholds((rawdata_dir / relative_path).read_bytes())
        except (OSError, FitParseError):
            logger.warning("Thresholds of workout %s could not be read", workout_id)
            failed_workout_ids.add(workout_id)
            continue
        queries.save_thresholds(session, workout_id, aerobic_bpm, anaerobic_bpm)
        stored += 1
    session.commit()
    return stored


def read_pending_thresholds(session_factory: Callable[[], Session], rawdata_dir: Path) -> int:
    """Read the thresholds of every workout whose FIT file was not read yet. Returns the count."""
    total, below_id = 0, None
    with session_factory() as session:
        while rows := queries.workouts_needing_thresholds(
            session, BATCH_SIZE, below_id, failed_workout_ids
        ):
            total += read_batch(session, rows, rawdata_dir)
            below_id = rows[-1].workout_id
    return total


def thresholds_job() -> None:
    """Worker job: read pending thresholds and log how many were stored."""
    stored = read_pending_thresholds(get_session_factory(), get_settings().rawdata_dir)
    if stored:
        logger.info("Suunto thresholds read for %s workouts", stored)
