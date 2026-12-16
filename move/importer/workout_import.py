"""Import one workout: summary row, raw FIT file, cleaned samples, laps, RR intervals, route.

An Ambit2 workout without GPS gets its watch clock corrected (see importer/watch_clock.py).
"""

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from move.cleaning.clean import clean_samples, heart_rate_coverage
from move.config import get_settings
from move.db.models import Workout
from move.db.queries.metrics import profile_for_metrics
from move.db.queries.sports import ActivityInfo, activity_infos, add_unknown_activity
from move.db.queries.suunto_thresholds import save_thresholds
from move.db.queries.workouts import replace_workout_details, upsert_raw_file, upsert_workout
from move.importer.fit_parser import FitParseError, parse_fit
from move.importer.fit_types import ParsedFit
from move.importer.raw_files import store_raw_file
from move.importer.summary import InvalidListItemError, summary_columns
from move.importer.watch_clock import (
    local_clock_shift,
    needs_clock_fix,
    offset_min_of,
    shift_parsed_fit,
)
from move.sportstracker.client import SportsTrackerClient
from move.sportstracker.errors import ApiError, NotFoundError

FIT_FILE_TYPE = "fit"
# Errors that concern one workout only: it is skipped now and tried again next run.
WORKOUT_ERRORS = (ApiError, FitParseError, InvalidListItemError, OSError)
# Unexpected data in one workout (a value the database refuses, a missing field) must not stop
# the whole synchronisation; it is logged with its traceback. Connection errors still are
# caught here too: after MAX_CONSECUTIVE_ERRORS in a row the run stops.
UNEXPECTED_WORKOUT_ERRORS = (SQLAlchemyError, ArithmeticError, LookupError, TypeError, ValueError)

logger = logging.getLogger(__name__)


@dataclass
class ImportContext:
    """What every workout import of one account needs."""

    session: Session
    client: SportsTrackerClient
    account_id: int
    rawdata_dir: Path
    activities: dict[int, ActivityInfo]


def activity_info_for(context: ImportContext, activity_id: int) -> ActivityInfo:
    """Return the sport of an activityId, registering an unknown one as 'other'."""
    info = context.activities.get(activity_id)
    if info is None:
        info = add_unknown_activity(context.session, activity_id)
        context.activities[activity_id] = info
        logger.info("Unknown activityId %s is stored as sport 'other'", activity_id)
    return info


def download_fit_or_none(client: SportsTrackerClient, workout_key: str) -> bytes | None:
    """Download the FIT file; None when Sports Tracker has none for this workout."""
    try:
        return client.download_fit(workout_key)
    except NotFoundError:
        logger.warning("No FIT file for workout %s: keeping the summary only", workout_key)
        return None


def warn_on_sport_mismatch(parsed: ParsedFit, info: ActivityInfo, workout_key: str) -> None:
    """Log when the watch recorded another sport than the activityId suggests."""
    if parsed.sport and info.fit_sport and parsed.sport != info.fit_sport:
        logger.warning(
            "Workout %s: FIT sport '%s', expected '%s'", workout_key, parsed.sport, info.fit_sport
        )


def correct_watch_clock(workout: Workout, parsed: ParsedFit) -> None:
    """Move an Ambit2 workout whose local clock was stored as UTC to the real time."""
    if not needs_clock_fix(parsed, workout.utc_offset_min):
        return
    shift = local_clock_shift(workout.start_time, ZoneInfo(get_settings().display_timezone))
    shift_parsed_fit(parsed, shift)
    workout.start_time += shift
    workout.utc_offset_min = offset_min_of(shift)


def profile_hr_max(context: ImportContext, workout: Workout) -> int | None:
    """HRmax of the profile valid on the workout's local date, as the metrics use it."""
    local_date = workout.start_time.astimezone(ZoneInfo(get_settings().display_timezone)).date()
    profile = profile_for_metrics(context.session, context.account_id, local_date)
    return profile.hr_max if profile is not None else None


def apply_fit(context: ImportContext, workout: Workout, content: bytes, info: ActivityInfo) -> None:
    """Parse and clean the FIT file and store its contents with the workout."""
    parsed = parse_fit(content)
    warn_on_sport_mismatch(parsed, info, workout.workout_key)
    correct_watch_clock(workout, parsed)
    hr_max = profile_hr_max(context, workout)
    samples, report = clean_samples(parsed.samples, info.sport_code, hr_max)
    replace_workout_details(
        context.session, workout.id, samples, parsed.laps, parsed.rr_intervals_ms
    )
    workout.device_name = parsed.device_name
    workout.hr_coverage = heart_rate_coverage(samples)
    workout.cleaning_report = report.as_dict()
    workout.source = "fit" if samples else "summary"
    store_thresholds(context.session, workout, parsed)


def store_thresholds(session: Session, workout: Workout, parsed: ParsedFit) -> None:
    """Store Suunto's ZoneSense thresholds of the FIT file (None when the watch had none)."""
    save_thresholds(
        session, workout.id, parsed.aerobic_threshold_bpm, parsed.anaerobic_threshold_bpm
    )


def import_workout(context: ImportContext, item: dict[str, Any]) -> None:
    """Import one item of the workout list, including its FIT file when there is one."""
    columns = summary_columns(item)
    info = activity_info_for(context, columns["activity_id"])
    content = download_fit_or_none(context.client, columns["workout_key"])
    workout = upsert_workout(context.session, context.account_id, columns)
    if content is None:
        return
    stored = store_raw_file(context.rawdata_dir, context.account_id, workout.workout_key, content)
    upsert_raw_file(context.session, workout.id, FIT_FILE_TYPE, stored)
    apply_fit(context, workout, content, info)


def try_import_workout(context: ImportContext, item: dict[str, Any]) -> bool:
    """Import a workout; on a workout-level error undo its changes and return False."""
    try:
        import_workout(context, item)
    except WORKOUT_ERRORS as error:
        undo_workout(context)
        logger.warning("Import of workout %s failed: %s", item.get("workoutKey"), error)
        return False
    except UNEXPECTED_WORKOUT_ERRORS:
        undo_workout(context)
        logger.exception("Import of workout %s failed unexpectedly", item.get("workoutKey"))
        return False
    return True


def undo_workout(context: ImportContext) -> None:
    """Roll back the changes of the failed workout and reload what the rollback expired."""
    context.session.rollback()
    context.activities = activity_infos(context.session)
