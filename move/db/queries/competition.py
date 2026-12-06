"""Data for the competition: sport time per person, sport and local day in a calendar year.

A person is the owner of the accounts: a user, or the admin for accounts without a user.
The charts name a person by their account names, the way Sports Tracker knows them.
"""

from collections import defaultdict
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from sqlalchemy import Date, cast, func, select
from sqlalchemy.orm import Session

from move.analysis.competition import SportDay
from move.db.models import Account, SportType, Workout
from move.db.queries.workout_list import base_query

SEPARATOR = " + "  # between the account names of one person


def year_bounds_utc(year: int, zone: ZoneInfo) -> tuple[datetime, datetime]:
    """Local midnight on 1 January of the year and of the next year."""
    return (
        datetime.combine(date(year, 1, 1), time.min, tzinfo=zone),
        datetime.combine(date(year + 1, 1, 1), time.min, tzinfo=zone),
    )


def competitor_names(session: Session) -> dict[int | None, str]:
    """Per person (user id, None for the admin) the names of their accounts, e.g. 'Jan + Werk'."""
    names: dict[int | None, list[str]] = defaultdict(list)
    for row in session.execute(select(Account.user_id, Account.display_name)):
        names[row.user_id].append(row.display_name)
    return {owner: SEPARATOR.join(sorted(accounts)) for owner, accounts in names.items()}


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
