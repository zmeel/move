"""Write imported workouts: the summary row, the samples, laps, RR intervals and raw files."""

from dataclasses import asdict
from typing import Any

from sqlalchemy import delete, insert, select, text
from sqlalchemy.orm import Session

from move.db.models import RawFile, Workout, WorkoutHrv, WorkoutLap, WorkoutSample
from move.db.queries.metrics import clear_workout_metrics
from move.importer.fit_types import Lap, Sample
from move.importer.raw_files import StoredFile

# The route is the line through all positions, in time order. Fewer than two: no route.
UPDATE_ROUTE_SQL = text(
    """
    UPDATE workouts
    SET route = CASE WHEN line.point_count >= 2 THEN line.geometry END
    FROM (
        SELECT ST_MakeLine(position ORDER BY ts) AS geometry, count(position) AS point_count
        FROM workout_samples
        WHERE workout_id = :workout_id AND position IS NOT NULL
    ) AS line
    WHERE workouts.id = :workout_id
    """
)


def known_workout_hashes(session: Session, account_id: int) -> dict[str, str]:
    """Return the list-item hash of every workout of an account, by workoutKey."""
    query = select(Workout.workout_key, Workout.list_item_hash).where(
        Workout.account_id == account_id
    )
    return {row.workout_key: row.list_item_hash for row in session.execute(query)}


def upsert_workout(session: Session, account_id: int, columns: dict[str, Any]) -> Workout:
    """Create the workout, or update it (and drop its outdated metrics) when it already exists."""
    workout = session.scalar(
        select(Workout).where(
            Workout.account_id == account_id, Workout.workout_key == columns["workout_key"]
        )
    )
    if workout is None:
        workout = Workout(account_id=account_id)
        session.add(workout)
    else:
        clear_workout_metrics(session, workout.id)
    for name, value in columns.items():
        setattr(workout, name, value)
    session.flush()
    return workout


def delete_workout_details(session: Session, workout_id: int) -> None:
    """Remove samples, laps and RR intervals (and so its DFA row), before a re-import."""
    for model in (WorkoutSample, WorkoutLap, WorkoutHrv):
        session.execute(delete(model).where(model.workout_id == workout_id))


def insert_samples(session: Session, workout_id: int, samples: list[Sample]) -> None:
    """Insert the samples of a workout in bulk."""
    if samples:
        rows = [{"workout_id": workout_id, **asdict(sample)} for sample in samples]
        session.execute(insert(WorkoutSample.__table__), rows)


def insert_laps(session: Session, workout_id: int, laps: list[Lap]) -> None:
    """Insert the laps of a workout, numbered from 0."""
    if laps:
        rows = [
            {"workout_id": workout_id, "lap_index": index, **asdict(lap)}
            for index, lap in enumerate(laps)
        ]
        session.execute(insert(WorkoutLap.__table__), rows)


def replace_workout_details(
    session: Session, workout_id: int, samples: list[Sample], laps: list[Lap], rr_ms: list[float]
) -> None:
    """Replace everything recorded inside a workout and rebuild its route."""
    delete_workout_details(session, workout_id)
    insert_samples(session, workout_id, samples)
    insert_laps(session, workout_id, laps)
    if rr_ms:
        session.add(WorkoutHrv(workout_id=workout_id, rr_intervals_ms=rr_ms))
    session.flush()
    session.execute(UPDATE_ROUTE_SQL, {"workout_id": workout_id})


def upsert_raw_file(session: Session, workout_id: int, file_type: str, stored: StoredFile) -> None:
    """Record where the raw file of a workout is, with its checksum."""
    raw_file = session.scalar(
        select(RawFile).where(RawFile.workout_id == workout_id, RawFile.file_type == file_type)
    )
    if raw_file is None:
        raw_file = RawFile(workout_id=workout_id, file_type=file_type)
        session.add(raw_file)
    raw_file.path = stored.relative_path
    raw_file.sha256 = stored.sha256
    raw_file.size_bytes = stored.size_bytes
