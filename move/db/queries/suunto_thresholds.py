"""Suunto's ZoneSense thresholds per workout (workout_suunto_thresholds)."""

from collections.abc import Collection

from sqlalchemy import Row, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from move.db.models import RawFile, WorkoutSuuntoThresholds

FIT_FILE_TYPE = "fit"


def save_thresholds(
    session: Session, workout_id: int, aerobic_bpm: float | None, anaerobic_bpm: float | None
) -> None:
    """Insert or replace the thresholds of a workout; None values mean the watch had none."""
    values = {"aerobic_threshold_bpm": aerobic_bpm, "anaerobic_threshold_bpm": anaerobic_bpm}
    statement = insert(WorkoutSuuntoThresholds).values(workout_id=workout_id, **values)
    update = statement.on_conflict_do_update(index_elements=["workout_id"], set_=values)
    session.execute(update)


def workouts_needing_thresholds(
    session: Session, limit: int, below_id: int | None, skip: Collection[int] = ()
) -> list[Row]:
    """(workout_id, path) of workouts with a stored FIT file that was not yet read, highest id
    first and below below_id, so a caller walks the list once; skip holds earlier failures."""
    done = select(WorkoutSuuntoThresholds.workout_id)
    query = select(RawFile.workout_id, RawFile.path).where(
        RawFile.file_type == FIT_FILE_TYPE,
        RawFile.workout_id.not_in(done),
        RawFile.workout_id.not_in(list(skip)),
    )
    if below_id is not None:
        query = query.where(RawFile.workout_id < below_id)
    return list(session.execute(query.order_by(RawFile.workout_id.desc()).limit(limit)))


def thresholds_of(session: Session, workout_id: int) -> WorkoutSuuntoThresholds | None:
    """The stored thresholds of a workout, if its FIT file was read."""
    return session.get(WorkoutSuuntoThresholds, workout_id)
