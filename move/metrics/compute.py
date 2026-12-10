"""Calculate the derived values of workouts and store them in workout_metrics.

The worker calls compute_pending_metrics every minute. Metrics are missing after an import,
and are removed when a profile, the settings or a sport mapping changes; raising
ALGORITHM_VERSION makes the worker calculate everything again.
"""

import logging
from collections.abc import Callable
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from move.analysis.hr_max import resolve_hr_max, suunto_hr_max
from move.analysis.records import POWER_WINDOWS_S
from move.analysis.workout_intensity import AnalysisSettings, Athlete, WorkoutSeries
from move.analysis.workout_metrics import (
    WorkoutFacts,
    WorkoutMetricsResult,
    calculate_workout_metrics,
)
from move.config import get_settings
from move.db.advisory_locks import lock_metrics_for_reading
from move.db.models import AthleteProfile, Workout
from move.db.queries import metrics as queries
from move.db.session import get_session_factory
from move.metrics.settings import load_analysis_settings, settings_for_account

# 2: Seiler zones on 82/87 % HRmax, estimated zones on the %HRmax equivalent, zone_method.
ALGORITHM_VERSION = 4
BATCH_SIZE = 50
RESULT_COLUMNS = (
    "intensity_source",
    "trimp",
    "met_minutes",
    "moderate_min",
    "vigorous_min",
    "time_in_zones_s",
    "seiler_zones_s",
    "zone_method",
    "efficiency_factor",
    "decoupling_pct",
    "flat_speed_ms",
    "estimated_power_w",
)
logger = logging.getLogger(__name__)
# Workouts whose calculation failed in this process; retried after a restart of the worker.
failed_workout_ids: set[int] = set()


def series_from(rows: list) -> WorkoutSeries:
    """Turn sample rows into columns."""
    return WorkoutSeries(
        timestamps=[row.ts for row in rows],
        heart_rates_bpm=[row.hr for row in rows],
        speeds_ms=[row.speed_ms for row in rows],
        elevations_m=[row.elevation_m for row in rows],
        distances_m=[row.distance_m for row in rows],
        temperatures_c=[row.temperature_c for row in rows],
        powers_w=[row.power_w for row in rows],
    )


def athlete_for(workout: Workout, profile: AthleteProfile, year: int) -> Athlete | None:
    """Profile values for the workout; VO2max falls back to the Suunto value of the workout."""
    hr_max = resolve_hr_max(
        profile.hr_max, suunto_hr_max(workout.raw_summary), profile.birth_year, year
    )
    if hr_max is None:
        return None
    vo2max = profile.vo2max or workout.vo2max
    # An estimated HRmax can still fall below the resting heart rate: then no reserve exists.
    hr_rest = profile.hr_rest if profile.hr_rest and profile.hr_rest < hr_max.bpm else None
    return Athlete(profile.sex, profile.weight_kg, hr_max.bpm, hr_rest, vo2max)


def metrics_values(workout_id: int, profile_id: int, result: WorkoutMetricsResult) -> dict:
    """The workout_metrics row for a result; every column is set, so no old value remains."""
    values = {name: getattr(result, name) for name in RESULT_COLUMNS}
    for window_s in POWER_WINDOWS_S:
        values[f"best_power_{window_s // 60}min_w"] = result.best_power_w.get(window_s)
    identity = {"workout_id": workout_id, "profile_id": profile_id}
    return {**identity, "algorithm_version": ALGORITHM_VERSION, **values}


def compute_workout(
    session: Session, workout: Workout, settings: AnalysisSettings, zone: ZoneInfo
) -> bool:
    """Calculate and store the metrics of one workout; False without a usable profile."""
    local_date = workout.start_time.astimezone(zone).date()
    profile = queries.profile_for_metrics(session, workout.account_id, local_date)
    athlete = athlete_for(workout, profile, local_date.year) if profile else None
    if athlete is None:
        return False
    account_settings = settings_for_account(session, settings, workout.account_id)
    sport = queries.sport_of(session, workout)
    met = queries.activity_met(session, workout) or sport.default_met
    facts = WorkoutFacts(sport.code, workout.duration_s, workout.hr_coverage or 0.0, met)
    series = series_from(queries.metric_samples(session, workout.id))
    result = calculate_workout_metrics(series, facts, athlete, account_settings)
    queries.save_metrics(session, metrics_values(workout.id, profile.id, result))
    return True


def compute_batch(session: Session, workout_ids: list[int]) -> int:
    """Calculate a batch; a failing workout is logged and skipped. Returns the number stored.

    The shared lock makes the web app wait with deleting metrics until the batch is stored,
    and the settings are read after it, so a batch never stores values from old settings.
    """
    lock_metrics_for_reading(session)
    settings = load_analysis_settings(session)
    zone, stored = ZoneInfo(get_settings().display_timezone), 0
    for workout_id in workout_ids:
        try:
            with session.begin_nested():
                stored += compute_workout(session, session.get(Workout, workout_id), settings, zone)
        except Exception:
            logger.exception("Metrics of workout %s could not be calculated", workout_id)
            failed_workout_ids.add(workout_id)
    session.commit()
    return stored


def compute_pending_metrics(session_factory: Callable[[], Session]) -> int:
    """Calculate all missing or outdated metrics, in batches. Returns the number stored.

    Pages walk the list once per call, so one without a usable profile cannot loop forever.
    """
    total, after = 0, None
    with session_factory() as session:
        while batch := queries.workouts_needing_metrics(
            session, ALGORITHM_VERSION, BATCH_SIZE, after, failed_workout_ids
        ):
            total += compute_batch(session, [row.id for row in batch])
            after = (batch[-1].start_time, batch[-1].id)
    return total


def compute_metrics_job() -> None:
    """Worker job: calculate pending metrics and log how many were stored."""
    stored = compute_pending_metrics(get_session_factory())
    if stored:
        logger.info("Metrics calculated for %s workouts", stored)
