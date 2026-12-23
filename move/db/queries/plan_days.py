"""The days of a plan: adding a route, listing with distance, renaming, ordering, deleting."""

from dataclasses import dataclass

from geoalchemy2.elements import WKTElement
from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from move.analysis.elevation import ElevationChange
from move.db.advisory_locks import lock_plan_days
from move.db.models import PlanDay
from move.planning.gpx import GpxPoint

WGS84 = 4326


@dataclass(frozen=True)
class DayRow:
    """A day as the plan page shows it; distance measured on the earth's surface."""

    id: int
    position: int
    name: str
    source_file: str
    distance_m: float
    ascent_m: float | None
    descent_m: float | None
    has_elevation: bool
    has_notes: bool  # notes with more than white space
    surface_status: str  # pending, done or failed (plan_surfaces.py)


def coordinates_wkt(points: list[GpxPoint], elevations_m: list[float] | None) -> str:
    """The points between brackets as WKT has them, longitude first; elevation 0 without one."""
    heights_m = elevations_m or [0.0] * len(points)
    coordinates = ", ".join(
        f"{point.lon} {point.lat} {height_m}"
        for point, height_m in zip(points, heights_m, strict=True)
    )
    return f"({coordinates})"


def line_wkt(points: list[GpxPoint], elevations_m: list[float] | None) -> str:
    """The points as a 3D WKT line."""
    return f"LINESTRING Z {coordinates_wkt(points, elevations_m)}"


def horizontal_length_m(route: ColumnElement) -> ColumnElement:
    """The length of a route over the ground on the ellipsoid, without its climbs and descents.

    ST_Length on a geography with Z would add the elevation changes to the distance.
    """
    return func.ST_Length(func.geography(func.ST_Force2D(route)))


def next_position(session: Session, plan_id: int) -> int:
    """The position after the last day of the plan; locks the positions of the plan."""
    lock_plan_days(session, plan_id)
    query = select(func.coalesce(func.max(PlanDay.position), 0)).where(PlanDay.plan_id == plan_id)
    return session.scalar(query) + 1


@dataclass(frozen=True)
class NewDay:
    """A route to add as a day: name, file it came from, points, elevations and climbing."""

    name: str
    source_file: str
    points: list[GpxPoint]
    elevations_m: list[float] | None
    elevation: ElevationChange | None


def add_day(session: Session, plan_id: int, new_day: NewDay, owner_id: int | None) -> PlanDay:
    """Add a route as the last day of the plan, owned by owner_id (None: the admin)."""
    elevation = new_day.elevation
    day = PlanDay(plan_id=plan_id, position=next_position(session, plan_id), name=new_day.name)
    day.route_owner_id = owner_id
    day.source_file = new_day.source_file
    day.route = WKTElement(line_wkt(new_day.points, new_day.elevations_m), srid=WGS84)
    day.has_elevation = new_day.elevations_m is not None
    day.ascent_m = elevation.ascent_m if elevation else None
    day.descent_m = elevation.descent_m if elevation else None
    session.add(day)
    session.flush()
    return day


def day_rows(session: Session, plan_id: int) -> list[DayRow]:
    """The days of a plan in order, with their length (PostGIS, on the ellipsoid)."""
    distance = horizontal_length_m(PlanDay.route)
    query = select(
        PlanDay.id,
        PlanDay.position,
        PlanDay.name,
        PlanDay.source_file,
        distance,
        PlanDay.ascent_m,
        PlanDay.descent_m,
        PlanDay.has_elevation,
        PlanDay.notes.regexp_match(r"\S"),
        PlanDay.surface_status,
    ).where(PlanDay.plan_id == plan_id)
    return [DayRow(*row) for row in session.execute(query.order_by(PlanDay.position))]


def plan_day(session: Session, plan_id: int, day_id: int) -> PlanDay | None:
    """A day of this plan, or None."""
    return session.scalar(select(PlanDay).where(PlanDay.plan_id == plan_id, PlanDay.id == day_id))


def move_day(session: Session, day: PlanDay, steps: int) -> None:
    """Swap the day with the one before (-1) or after (+1) it; nothing at either end."""
    lock_plan_days(session, day.plan_id)
    query = select(PlanDay).where(PlanDay.plan_id == day.plan_id).order_by(PlanDay.position)
    days = list(session.scalars(query.execution_options(populate_existing=True)))
    index = days.index(day)
    other_index = index + steps
    if not 0 <= other_index < len(days):
        return
    other = days[other_index]
    day.position, other.position = other.position, day.position
    session.flush()


def day_lines(
    session: Session, plan_id: int, tolerance_deg: float, day_id: int | None = None
) -> list[tuple[int, str]]:
    """(day id, GeoJSON of the simplified route) per day (or only day_id), in order."""
    simplified = func.ST_SimplifyPreserveTopology(PlanDay.route, tolerance_deg)
    query = select(PlanDay.id, func.ST_AsGeoJSON(simplified)).where(PlanDay.plan_id == plan_id)
    if day_id is not None:
        query = query.where(PlanDay.id == day_id)
    return [tuple(row) for row in session.execute(query.order_by(PlanDay.position))]
