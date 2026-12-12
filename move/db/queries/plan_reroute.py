"""Changing a plan day's route: points on it, a stretch's length and climbing, the route with
a stretch replaced by a new line (from BRouter) or turned around, and the route before that.
"""

from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from move.db.models import PlanDay, PlanDaySurface
from move.db.queries.plan_days import horizontal_length_m
from move.planning.surfaces import SurfaceStretch

WGS84 = 4326
SECTION_ELEVATIONS = text(
    "SELECT ST_Z((point).geom) "
    "FROM plan_days, ST_DumpPoints(ST_LineSubstring(route, :start, :end)) AS point "
    "WHERE plan_days.id = :day_id ORDER BY (point).path"
)


def point_at(session: Session, day_id: int, fraction: float) -> tuple[float, float]:
    """(lon, lat) of the place at this fraction of the day's route."""
    point = func.ST_LineInterpolatePoint(func.ST_Force2D(PlanDay.route), fraction)
    query = select(func.ST_X(point), func.ST_Y(point)).where(PlanDay.id == day_id)
    lon, lat = session.execute(query).one()
    return lon, lat


def section_length_m(session: Session, day_id: int, start: float, end: float) -> float:
    """The length over the ground of the route between two fractions."""
    part = func.ST_LineSubstring(PlanDay.route, start, end)
    return session.scalar(select(horizontal_length_m(part)).where(PlanDay.id == day_id))


def section_elevations(session: Session, day_id: int, start: float, end: float) -> list[float]:
    """The elevation of every point of the route between two fractions, in order."""
    values = {"day_id": day_id, "start": start, "end": end}
    return list(session.scalars(SECTION_ELEVATIONS, values))


def line_wkt(coordinates: list[tuple[float, float, float]]) -> str:
    """A 3D line in EWKT, from (lon, lat, elevation) points."""
    points = ", ".join(f"{lon} {lat} {elevation}" for lon, lat, elevation in coordinates)
    return f"SRID={WGS84};LINESTRING Z ({points})"


def line_length_m(session: Session, coordinates: list[tuple[float, float, float]]) -> float:
    """The length over the ground of a line, measured as routes are."""
    return session.scalar(select(horizontal_length_m(func.ST_GeomFromEWKT(line_wkt(coordinates)))))


def route_with_section(
    session: Session, day_id: int, start: float, end: float, part_wkt: str
) -> object:
    """The day's route with the stretch between two fractions replaced by the line part_wkt."""
    route = PlanDay.route
    first = func.ST_LineSubstring(route, 0.0, start)
    last = func.ST_LineSubstring(route, end, 1.0)
    joined = func.ST_MakeLine(func.ST_MakeLine(first, func.ST_GeomFromEWKT(part_wkt)), last)
    query = select(func.ST_RemoveRepeatedPoints(joined)).where(PlanDay.id == day_id)
    return session.scalar(query)


def extended_route(session: Session, day_id: int, part_wkt: str, *, at_start: bool) -> object:
    """The day's route with the line part_wkt before its start or after its end."""
    part = func.ST_GeomFromEWKT(part_wkt)
    joined = (
        func.ST_MakeLine(part, PlanDay.route) if at_start else func.ST_MakeLine(PlanDay.route, part)
    )
    query = select(func.ST_RemoveRepeatedPoints(joined)).where(PlanDay.id == day_id)
    return session.scalar(query)


def day_stretches(session: Session, day_id: int) -> list[SurfaceStretch]:
    """The stored surface of the day, in order."""
    stretch = PlanDaySurface
    query = select(stretch).where(stretch.day_id == day_id).order_by(stretch.start_fraction)
    return [
        SurfaceStretch(row.start_fraction, row.end_fraction, row.surface, row.osm_surface)
        for row in session.scalars(query)
    ]


def replace_stretches(session: Session, day_id: int, stretches: list[SurfaceStretch]) -> None:
    """Store these stretches as the day's surface, instead of the ones it had."""
    session.execute(delete(PlanDaySurface).where(PlanDaySurface.day_id == day_id))
    session.add_all(PlanDaySurface(day_id=day_id, **vars(stretch)) for stretch in stretches)


def reversed_route(session: Session, day_id: int) -> object:
    """The day's route the other way round: its end becomes its start."""
    return session.scalar(select(func.ST_Reverse(PlanDay.route)).where(PlanDay.id == day_id))


def is_reversed(session: Session, day_id: int) -> bool:
    """Whether the day's route is its previous route turned around, point for point."""
    same = func.ST_OrderingEquals(PlanDay.route, func.ST_Reverse(PlanDay.previous_route))
    return bool(session.scalar(select(same).where(PlanDay.id == day_id)))


def previous_line(session: Session, plan_id: int, day_id: int, tolerance_deg: float) -> str | None:
    """GeoJSON of the day's simplified route before its last change; None if there is none."""
    simplified = func.ST_SimplifyPreserveTopology(PlanDay.previous_route, tolerance_deg)
    query = select(func.ST_AsGeoJSON(simplified)).where(
        PlanDay.id == day_id, PlanDay.plan_id == plan_id
    )
    return session.scalar(query)
