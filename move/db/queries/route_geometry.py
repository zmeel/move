"""Measuring and changing a route given as a value (a stored LINESTRINGZ): the route of a day
or a version of it in the route editor. Places on it, stretch lengths and elevations, and the
route with a stretch replaced, made longer, cut shorter or turned around, done in PostGIS.

Fractions are of the flat route (0 = start, 1 = end), as ST_LineSubstring measures them.
"""

import json
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from move.db.queries.plan_days import horizontal_length_m

WGS84 = 4326
Route = object  # a route as stored: GeoAlchemy's WKBElement of a LINESTRINGZ


@dataclass(frozen=True)
class RoutePosition:
    """Where a place lies along a route: as a fraction, and how far from the route it is."""

    fraction: float
    distance_from_route_m: float
    route_length_m: float


def locate(session: Session, route: Route, lat: float, lon: float) -> RoutePosition:
    """The nearest place on the route to the point."""
    point = func.ST_SetSRID(func.ST_MakePoint(lon, lat), WGS84)
    line = select(func.ST_Force2D(route).label("line")).cte("line")
    query = select(
        func.ST_LineLocatePoint(line.c.line, point),
        func.ST_Distance(func.geography(line.c.line), func.geography(point)),
        horizontal_length_m(line.c.line),
    )
    return RoutePosition(*session.execute(query).one())


def point_at(session: Session, route: Route, fraction: float) -> tuple[float, float, float]:
    """(lon, lat, elevation) of the place at this fraction of the route."""
    point = select(func.ST_LineInterpolatePoint(route, fraction).label("point")).cte("point")
    query = select(func.ST_X(point.c.point), func.ST_Y(point.c.point), func.ST_Z(point.c.point))
    lon, lat, elevation = session.execute(query).one()
    return lon, lat, elevation


def length_m(session: Session, route: Route, start: float = 0.0, end: float = 1.0) -> float:
    """The length over the ground of the route between two fractions."""
    return session.scalar(select(horizontal_length_m(func.ST_LineSubstring(route, start, end))))


def flat_length(session: Session, route: Route) -> float:
    """The flat length of the route in degrees: the measure of fractions."""
    return session.scalar(select(func.ST_Length(func.ST_Force2D(route))))


def elevations(session: Session, route: Route, start: float = 0.0, end: float = 1.0) -> list:
    """The elevation of every point of the route between two fractions, in order."""
    line = session.scalar(select(func.ST_AsGeoJSON(func.ST_LineSubstring(route, start, end))))
    return [point[2] for point in json.loads(line)["coordinates"]]


def line_wkt(coordinates: list[tuple[float, float, float]]) -> str:
    """A 3D line in EWKT, from (lon, lat, elevation) points."""
    points = ", ".join(f"{lon} {lat} {elevation}" for lon, lat, elevation in coordinates)
    return f"SRID={WGS84};LINESTRING Z ({points})"


def line_length_m(session: Session, coordinates: list[tuple[float, float, float]]) -> float:
    """The length over the ground of a line, measured as routes are."""
    return session.scalar(select(horizontal_length_m(func.ST_GeomFromEWKT(line_wkt(coordinates)))))


def with_section(session: Session, route: Route, section: tuple[float, float], part_wkt: str):
    """The route with the stretch between two fractions replaced by the line part_wkt; at the
    start (or end) of the route, nothing of the route comes before (or after) the line."""
    start, end = section
    joined = func.ST_GeomFromEWKT(part_wkt)
    if start > 0.0:
        joined = func.ST_MakeLine(func.ST_LineSubstring(route, 0.0, start), joined)
    if end < 1.0:
        joined = func.ST_MakeLine(joined, func.ST_LineSubstring(route, end, 1.0))
    return session.scalar(select(func.ST_RemoveRepeatedPoints(joined)))


def extended(session: Session, route: Route, part_wkt: str, *, at_start: bool) -> Route:
    """The route with the line part_wkt before its start or after its end."""
    part = func.ST_GeomFromEWKT(part_wkt)
    joined = func.ST_MakeLine(part, route) if at_start else func.ST_MakeLine(route, part)
    return session.scalar(select(func.ST_RemoveRepeatedPoints(joined)))


def substring(session: Session, route: Route, start: float, end: float) -> Route:
    """The part of the route between two fractions, elevations included."""
    return session.scalar(select(func.ST_LineSubstring(route, start, end)))


def reversed_route(session: Session, route: Route) -> Route:
    """The route the other way round: its end becomes its start."""
    return session.scalar(select(func.ST_Reverse(route)))


def same_route(session: Session, first: Route, second: Route) -> bool:
    """Whether two routes are the same, point for point and in the same order."""
    return bool(session.scalar(select(func.ST_OrderingEquals(first, second))))


def route_geojson(session: Session, route: Route, tolerance_deg: float) -> str:
    """GeoJSON of the route, simplified (elevations kept)."""
    return session.scalar(select(func.ST_AsGeoJSON(func.ST_Simplify(route, tolerance_deg))))
