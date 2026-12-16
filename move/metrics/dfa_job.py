"""Calculate DFA alpha1 of workouts with RR intervals and store it in workout_dfa.

The worker runs this every minute next to the metrics job. A new import has no row yet, a
re-import removes it together with the RR intervals, and raising DFA_ALGORITHM_VERSION makes
the worker calculate every workout again. No athlete profile is needed.
"""

import logging
from collections.abc import Callable

from sqlalchemy.orm import Session

from move.analysis.dfa_summary import DfaSummary, dfa_summary
from move.analysis.dfa_windows import dfa_windows
from move.db.queries import dfa as queries
from move.db.session import get_session_factory

# 2: windows whose heart rate changes more than 10 bpm get no alpha1.
DFA_ALGORITHM_VERSION = 2
BATCH_SIZE = 20  # a long workout has tens of thousands of beats
logger = logging.getLogger(__name__)
# Workouts whose calculation failed in this process; retried after a restart of the worker.
failed_workout_ids: set[int] = set()


def dfa_values(workout_id: int, summary: DfaSummary) -> dict:
    """The workout_dfa row for a summary."""
    return {
        "workout_id": workout_id,
        "algorithm_version": DFA_ALGORITHM_VERSION,
        "window_count": summary.window_count,
        "skipped_count": summary.skipped_count,
        "unstable_count": summary.unstable_count,
        "artefact_share": summary.artefact_share,
        "alpha1_median": summary.alpha1_median,
        "hrvt1_bpm": summary.hrvt1_bpm,
        "alpha1_zones_s": list(summary.zone_times_s),
    }


def compute_dfa_batch(session: Session, workout_ids: list[int]) -> int:
    """Calculate a batch; a failing workout is logged and skipped. Returns the number stored."""
    stored = 0
    for workout_id in workout_ids:
        try:
            with session.begin_nested():
                summary = dfa_summary(
                    dfa_windows(queries.rr_intervals_for_dfa(session, workout_id))
                )
                queries.save_dfa(session, dfa_values(workout_id, summary))
                stored += 1
        except Exception:
            logger.exception("DFA alpha1 of workout %s could not be calculated", workout_id)
            failed_workout_ids.add(workout_id)
    session.commit()
    return stored


def compute_pending_dfa(session_factory: Callable[[], Session]) -> int:
    """Calculate every missing or outdated DFA row, in batches. Returns the number stored."""
    total, below_id = 0, None
    with session_factory() as session:
        while batch := queries.workouts_needing_dfa(
            session, DFA_ALGORITHM_VERSION, BATCH_SIZE, below_id, failed_workout_ids
        ):
            total += compute_dfa_batch(session, batch)
            below_id = batch[-1]
    return total


def compute_dfa_job() -> None:
    """Worker job: calculate pending DFA alpha1 and log how many were stored."""
    stored = compute_pending_dfa(get_session_factory())
    if stored:
        logger.info("DFA alpha1 calculated for %s workouts", stored)
