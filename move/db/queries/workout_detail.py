"""Everything the workout page shows: summary, samples, route, laps and the valid profile."""

import json
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from move.db.models import (
    Account,
    ActivityType,
    AthleteProfile,
    SportType,
    Workout,
    WorkoutLap,
    WorkoutMetrics,
    WorkoutSample,
)

CHART_COLUMNS = (
    WorkoutSample.ts,
    WorkoutSample.hr,
    WorkoutSample.speed_ms,
    WorkoutSample.elevation_m,
    WorkoutSample.cadence,
    WorkoutSample.power_w,
)


@dataclass(frozen=True)
class WorkoutDetail:
    """A workout with the names of its account, sport and Sports Tracker activity."""

    workout: Workout
    account_name: str
    sport_code: str
    sport_name: str
    activity_name: str


def get_workout_detail(session: Session, workout_id: int) -> WorkoutDetail | None:
    """Return the workout with its names, or None when it does not exist."""
    query = (
        select(Workout, Account.display_name, SportType.code, SportType.name_nl, ActivityType.name)
        .join(Account, Workout.account_id == Account.id)
        .join(ActivityType, Workout.activity_id == ActivityType.activity_id)
        .join(SportType, ActivityType.sport_type_id == SportType.id)
        .where(Workout.id == workout_id)
    )
    result = session.execute(query).first()
    return None if result is None else WorkoutDetail(*result)


def chart_samples(session: Session, workout_id: int) -> list[Any]:
    """Return time, heart rate, speed, elevation, cadence and power of every sample."""
    query = select(*CHART_COLUMNS).where(WorkoutSample.workout_id == workout_id)
    return list(session.execute(query.order_by(WorkoutSample.ts)))


def route_geojson(session: Session, workout_id: int) -> dict | None:
    """Return the route as a GeoJSON LineString (lon, lat), or None without GPS."""
    query = select(func.ST_AsGeoJSON(Workout.route)).where(Workout.id == workout_id)
    geometry = session.scalar(query)
    return None if geometry is None else json.loads(geometry)


def laps_of(session: Session, workout_id: int) -> list[WorkoutLap]:
    """Return the laps of a workout in order."""
    query = select(WorkoutLap).where(WorkoutLap.workout_id == workout_id)
    return list(session.scalars(query.order_by(WorkoutLap.lap_index)))


def profile_valid_on(session: Session, account_id: int, on_date: date) -> AthleteProfile | None:
    """Return the profile that applied on a date: the latest one starting on or before it."""
    query = select(AthleteProfile).where(
        AthleteProfile.account_id == account_id, AthleteProfile.valid_from <= on_date
    )
    return session.scalar(query.order_by(AthleteProfile.valid_from.desc()).limit(1))


def birth_year_of(session: Session, account_id: int) -> int | None:
    """Return the birth year from any profile of the account (it does not change)."""
    query = select(AthleteProfile.birth_year).where(AthleteProfile.account_id == account_id)
    return session.scalar(query.limit(1))


def metrics_of(session: Session, workout_id: int) -> WorkoutMetrics | None:
    """The derived values Move calculated for the workout, if the worker has done so."""
    return session.get(WorkoutMetrics, workout_id)


def workout_account_id(session: Session, workout_id: int) -> int | None:
    """The account a workout belongs to, or None when the workout does not exist."""
    return session.scalar(select(Workout.account_id).where(Workout.id == workout_id))
