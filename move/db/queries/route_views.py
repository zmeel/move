"""A route given as a value (route_geometry.py), for the route editor's map: the points of its
elevation profile, its surface stretches as lines with their distances, and its legs.
"""

import json
from dataclasses import dataclass

from geoalchemy2 import Geometry
from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

from move.db.queries.plan_profile import ProfilePoint
from move.db.queries.plan_surface_rows import LINE_DECIMALS, StretchRow
from move.db.queries.route_geometry import Route
from move.planning.legs import RouteLeg
from move.planning.surfaces import SurfaceStretch

# Distance from the start: the sum of the geodesic steps between the points (as plan_profile).
ROUTE_POINTS = text("""
WITH points AS (
    SELECT (dump).path[1] AS index, (dump).geom AS geom FROM ST_DumpPoints(:route) AS dump
), steps AS (
    SELECT index, geom, COALESCE(ST_Distance(geography(geom),
           geography(LAG(geom) OVER (ORDER BY index))), 0) AS step_m
    FROM points
)
SELECT SUM(step_m) OVER (ORDER BY index), ST_Z(geom), ST_Y(geom), ST_X(geom)
FROM steps ORDER BY index
""").bindparams(bindparam("route", type_=Geometry))
# A stretch starts where the ones before it end, as stretch_rows measures them.
STRETCH_LINES = text("""
WITH route AS MATERIALIZED (
    SELECT ST_Force2D(:route) AS line
), parts AS (
    SELECT item.index, item.value ->> 2 AS surface,
           ST_LineSubstring(route.line, (item.value ->> 0)::float8, (item.value ->> 1)::float8)
               AS part
    FROM route, jsonb_array_elements(CAST(:stretches AS jsonb)) WITH ORDINALITY
        AS item(value, index)
), measured AS (
    SELECT index, surface, part, ST_Length(geography(part)) AS length_m FROM parts
)
SELECT surface, SUM(length_m) OVER (ORDER BY index) - length_m, length_m,
       ST_AsGeoJSON(ST_Simplify(part, :tolerance), :decimals)
FROM measured ORDER BY index
""").bindparams(bindparam("route", type_=Geometry))

LEG_LINES = text("""
WITH route AS MATERIALIZED (
    SELECT ST_Force2D(:route) AS line
), parts AS (
    SELECT item.index, ST_LineSubstring(route.line, (item.value ->> 0)::float8,
                                        (item.value ->> 1)::float8) AS part
    FROM route, jsonb_array_elements(CAST(:legs AS jsonb)) WITH ORDINALITY AS item(value, index)
)
SELECT ST_AsGeoJSON(ST_Simplify(part, :tolerance), :decimals), ST_Length(geography(part)),
       ST_Y(ST_StartPoint(part)), ST_X(ST_StartPoint(part)),
       ST_Y(ST_EndPoint(part)), ST_X(ST_EndPoint(part))
FROM parts ORDER BY index
""").bindparams(bindparam("route", type_=Geometry))


@dataclass(frozen=True)
class LegLine:
    """A leg on the map: its line (GeoJSON), length, and where it starts and ends (lat, lon)."""

    geojson: str
    length_m: float
    start: tuple[float, float]
    end: tuple[float, float]


def route_profile_points(session: Session, day_id: int, route: Route) -> list[ProfilePoint]:
    """Every point of the route with its distance from the start, as points of day_id."""
    rows = session.execute(ROUTE_POINTS, {"route": route})
    return [ProfilePoint(day_id, *row) for row in rows]


def route_stretch_rows(
    session: Session, day_id: int, route: Route, stretches: list[SurfaceStretch], tolerance: float
) -> list[StretchRow]:
    """The stretches along the route as lines (GeoJSON), with where they start and their length."""
    items = [[s.start_fraction, s.end_fraction, s.surface] for s in stretches]
    values = {"route": route, "stretches": json.dumps(items), "tolerance": tolerance,
              "decimals": LINE_DECIMALS}  # fmt: skip
    return [StretchRow(day_id, *row) for row in session.execute(STRETCH_LINES, values)]


def leg_lines(
    session: Session, route: Route, legs: list[RouteLeg], tolerance: float
) -> list[LegLine]:
    """The legs of the route as lines, in order."""
    items = [[leg.start_fraction, leg.end_fraction] for leg in legs]
    values = {"route": route, "legs": json.dumps(items), "tolerance": tolerance,
              "decimals": LINE_DECIMALS}  # fmt: skip
    return [
        LegLine(line, length_m, (start_lat, start_lon), (end_lat, end_lon))
        for line, length_m, start_lat, start_lon, end_lat, end_lon in session.execute(
            LEG_LINES, values
        )
    ]
