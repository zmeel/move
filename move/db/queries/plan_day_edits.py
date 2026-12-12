"""Splitting a plan day at a point and joining a day with the next one, done in PostGIS.

The route keeps its elevations (Z): ST_LineSubstring interpolates them at the split point.
"""

from dataclasses import dataclass

from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from move.db.advisory_locks import lock_plan_days
from move.db.models import PlanDay
from move.db.queries.plan_days import horizontal_length_m

WGS84 = 4326
ELEVATIONS = text(
    "SELECT ST_Z((point).geom) FROM plan_days, ST_DumpPoints(route) AS point "
    "WHERE plan_days.id = :day_id ORDER BY (point).path"
)


@dataclass(frozen=True)
class RoutePosition:
    """Where a clicked point lies along a route: as a fraction, and how far from it."""

    fraction: float
    distance_from_route_m: float
    route_length_m: float


def locate_on_route(session: Session, day_id: int, lat: float, lon: float) -> RoutePosition:
    """The nearest place on the route to the point (0 = start, 1 = end)."""
    point = func.ST_SetSRID(func.ST_MakePoint(lon, lat), WGS84)
    flat_route = func.ST_Force2D(PlanDay.route)
    query = select(
        func.ST_LineLocatePoint(flat_route, point),
        func.ST_Distance(func.geography(flat_route), func.geography(point)),
        horizontal_length_m(PlanDay.route),
    ).where(PlanDay.id == day_id)
    return RoutePosition(*session.execute(query).one())


def route_part(session: Session, day_id: int, start: float, end: float) -> object:
    """The stretch of the route between two fractions, elevations included."""
    part = func.ST_LineSubstring(PlanDay.route, start, end)
    return session.scalar(select(part).where(PlanDay.id == day_id))


def route_elevations(session: Session, day_id: int) -> list[float]:
    """The elevation (Z) of every point of the route, in order."""
    return list(session.scalars(ELEVATIONS, {"day_id": day_id}))


def make_room_after(session: Session, day: PlanDay) -> None:
    """Move every later day one position on, so a new day fits right after this one."""
    lock_plan_days(session, day.plan_id)
    session.refresh(day, ["position"])  # another request may have moved it meanwhile
    later = (PlanDay.plan_id == day.plan_id) & (PlanDay.position > day.position)
    session.execute(update(PlanDay).where(later).values(position=PlanDay.position + 1))


def lock_day(session: Session, day: PlanDay) -> None:
    """Lock the plan's days (always first, so edits never deadlock) and this day's row, read anew.

    The worker may just have stored the day's surface; a split or join must see that.
    """
    lock_plan_days(session, day.plan_id)
    session.refresh(day, with_for_update=True)


def lock_next_day(session: Session, day: PlanDay) -> PlanDay | None:
    """The day after this one, with both rows locked and read again until the transaction ends.

    A notes save on either day waits, then finds a new version (or no day) and is refused.
    """
    lock_day(session, day)
    later = (PlanDay.plan_id == day.plan_id) & (PlanDay.position > day.position)
    query = select(PlanDay).where(later).order_by(PlanDay.position).limit(1).with_for_update()
    return session.scalar(query.execution_options(populate_existing=True))


def joined_route(session: Session, first_id: int, second_id: int) -> object:
    """The two routes as one line; a point where they meet appears only once."""
    first = select(PlanDay.route).where(PlanDay.id == first_id).scalar_subquery()
    second = select(PlanDay.route).where(PlanDay.id == second_id).scalar_subquery()
    return session.scalar(select(func.ST_RemoveRepeatedPoints(func.ST_MakeLine(first, second))))


def days_in_order(session: Session, plan_id: int) -> list[PlanDay]:
    """All days of a plan, in their order."""
    query = select(PlanDay).where(PlanDay.plan_id == plan_id).order_by(PlanDay.position)
    return list(session.scalars(query))
