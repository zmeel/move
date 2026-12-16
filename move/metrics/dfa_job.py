"""Calculate DFA alpha1 of workouts with RR intervals and store it in workout_dfa.

The worker runs this every minute next to the metrics job. A new import has no row yet, a
re-import removes it together with the RR intervals, and raising DFA_ALGORITHM_VERSION makes
the worker calculate every workout again. A profile is optional: it may set personal alpha1
levels, and changing a profile deletes the rows of its account (save_profile).
"""

import logging
from collections.abc import Callable
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from move.analysis.dfa_summary import DEFAULT_LEVELS, Alpha1Levels, DfaSummary, dfa_summary
from move.analysis.dfa_windows import DfaWindow, dfa_windows
from move.config import get_settings
from move.db.advisory_locks import lock_metrics_for_reading
from move.db.models import AthleteProfile, Workout
from move.db.queries import dfa as queries
from move.db.queries.metrics import profile_for_metrics
from move.db.session import get_session_factory

# 2: windows whose heart rate changes more than 10 bpm get no alpha1.
# 3: the heart rate and alpha1 of every window are kept (window_hr_bpm, window_alpha1).
DFA_ALGORITHM_VERSION = 3
BATCH_SIZE = 20  # a long workout has tens of thousands of beats
logger = logging.getLogger(__name__)
# Workouts whose calculation failed in this process; retried after a restart of the worker.
failed_workout_ids: set[int] = set()


def levels_of(profile: AthleteProfile | None) -> Alpha1Levels:
    """The profile's alpha1 levels; an empty level (or no profile) keeps the default."""
    if profile is None:
        return DEFAULT_LEVELS
    aerobic, anaerobic = profile.alpha1_aerobic, profile.alpha1_anaerobic
    return Alpha1Levels(
        aerobic=DEFAULT_LEVELS.aerobic if aerobic is None else aerobic,
        anaerobic=DEFAULT_LEVELS.anaerobic if anaerobic is None else anaerobic,
    )


def levels_for_workout(session: Session, workout_id: int, zone: ZoneInfo) -> Alpha1Levels:
    """The levels of the profile valid on the local date of the workout."""
    workout = session.get(Workout, workout_id)
    local_date = workout.start_time.astimezone(zone).date()
    return levels_of(profile_for_metrics(session, workout.account_id, local_date))


def dfa_values(workout_id: int, summary: DfaSummary, levels: Alpha1Levels) -> dict:
    """The workout_dfa row for a summary calculated at the given levels."""
    return {
        "workout_id": workout_id,
        "algorithm_version": DFA_ALGORITHM_VERSION,
        "alpha1_aerobic": levels.aerobic,
        "alpha1_anaerobic": levels.anaerobic,
        "window_count": summary.window_count,
        "skipped_count": summary.skipped_count,
        "unstable_count": summary.unstable_count,
        "artefact_share": summary.artefact_share,
        "alpha1_median": summary.alpha1_median,
        "hrvt1_bpm": summary.hrvt1_bpm,
        "alpha1_zones_s": list(summary.zone_times_s),
    }


def window_values(windows: list[DfaWindow]) -> dict:
    """Heart rate and alpha1 of the windows that have both, for the level estimate."""
    valid = [w for w in windows if w.alpha1 is not None and w.hr_bpm is not None]
    return {
        "window_hr_bpm": [w.hr_bpm for w in valid],
        "window_alpha1": [w.alpha1 for w in valid],
    }


def compute_dfa_workout(session: Session, workout_id: int, zone: ZoneInfo) -> None:
    """Calculate and store the DFA row of one workout."""
    levels = levels_for_workout(session, workout_id, zone)
    windows = dfa_windows(queries.rr_intervals_for_dfa(session, workout_id))
    values = dfa_values(workout_id, dfa_summary(windows, levels), levels)
    queries.save_dfa(session, {**values, **window_values(windows)})


def compute_dfa_batch(session: Session, workout_ids: list[int]) -> int:
    """Calculate a batch; a failing workout is logged and skipped. Returns the number stored.

    The shared metrics lock keeps a profile change waiting until the batch is stored.
    """
    lock_metrics_for_reading(session)
    zone, stored = ZoneInfo(get_settings().display_timezone), 0
    for workout_id in workout_ids:
        try:
            with session.begin_nested():
                compute_dfa_workout(session, workout_id, zone)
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
