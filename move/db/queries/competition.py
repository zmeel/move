"""Data for the competition: sport time per person, sport and local day in a calendar year.

A person is the owner of the accounts: a user, or the admin for accounts without a user.
The charts name a person by their account names (see `people.list_people`).
"""

from datetime import date, datetime, time
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import Date, cast, func, select
from sqlalchemy.orm import Session

from move.analysis.competition import SportDay
from move.analysis.sport_summary import TRIMP_OUTLIER_ABOVE, SportTotals
from move.db.models import Account, SportType, Workout, WorkoutMetrics
from move.db.queries.workout_list import base_query


def year_bounds_utc(year: int, zone: ZoneInfo) -> tuple[datetime, datetime]:
    """Local midnight on 1 January of the year and of the next year."""
    return (
        datetime.combine(date(year, 1, 1), time.min, tzinfo=zone),
        datetime.combine(date(year + 1, 1, 1), time.min, tzinfo=zone),
    )


def yearly_sport_days(
    session: Session, year: int, zone: ZoneInfo, names: dict[int | None, str]
) -> list[SportDay]:
    """Seconds of sport per person, sport and local day in the calendar year (all sports)."""
    start, end = year_bounds_utc(year, zone)
    local_day = cast(func.timezone(zone.key, Workout.start_time), Date).label("day")
    duration_s = func.sum(Workout.duration_s).label("duration_s")
    query = base_query(Account.user_id, SportType.code, local_day, duration_s)
    query = query.where(Workout.start_time >= start, Workout.start_time < end)
    rows = session.execute(query.group_by(Account.user_id, SportType.code, local_day))
    return [SportDay(names[row.user_id], row.code, row.day, row.duration_s) for row in rows]


def years_with_workouts(session: Session, zone: ZoneInfo) -> list[int]:
    """The calendar years (local time) in which any workout started, newest first."""
    local_year = func.extract("year", func.timezone(zone.key, Workout.start_time))
    query = select(local_year.label("year")).distinct().order_by(local_year.desc())
    return [int(year) for year in session.scalars(query)]


def sport_total_columns() -> list:
    """Counts and sums per person and sport; distance sums only over workouts with a distance."""
    has_distance = Workout.distance_m > 0
    usable_trimp = WorkoutMetrics.trimp <= TRIMP_OUTLIER_ABOVE
    return [
        func.count(Workout.id).label("workout_count"),
        func.sum(Workout.duration_s).label("duration_s"),
        func.coalesce(func.sum(Workout.distance_m).filter(has_distance), 0).label("distance_m"),
        func.count(Workout.id).filter(has_distance).label("distance_workout_count"),
        func.coalesce(func.sum(Workout.duration_s).filter(has_distance), 0).label("distance_s"),
        func.coalesce(func.sum(WorkoutMetrics.trimp).filter(usable_trimp), 0).label("trimp_sum"),
        func.count(WorkoutMetrics.trimp).filter(usable_trimp).label("trimp_count"),
        func.coalesce(func.sum(Workout.suunto_pte), 0).label("pte_sum"),
        func.count(Workout.suunto_pte).label("pte_count"),
    ]


def yearly_sport_totals(
    session: Session, year: int, zone: ZoneInfo, names: dict[int | None, str], codes: list[str]
) -> list[SportTotals]:
    """Season totals per person for these sports (TRIMP above 200 left out as an outlier)."""
    start, end = year_bounds_utc(year, zone)
    query = base_query(Account.user_id, SportType.code, *sport_total_columns())
    query = query.outerjoin(WorkoutMetrics, WorkoutMetrics.workout_id == Workout.id)
    query = query.where(Workout.start_time >= start, Workout.start_time < end)
    query = query.where(SportType.code.in_(codes)).group_by(Account.user_id, SportType.code)
    return [sport_totals(row, names[row.user_id]) for row in session.execute(query)]


def sport_totals(row: Any, person: str) -> SportTotals:
    """One result row as SportTotals."""
    return SportTotals(
        person=person,
        sport=row.code,
        workout_count=row.workout_count,
        duration_s=float(row.duration_s),
        distance_m=float(row.distance_m),
        distance_workout_count=row.distance_workout_count,
        distance_duration_s=float(row.distance_s),
        trimp_sum=float(row.trimp_sum),
        trimp_count=row.trimp_count,
        pte_sum=float(row.pte_sum),
        pte_count=row.pte_count,
    )
