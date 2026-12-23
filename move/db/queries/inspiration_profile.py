"""The points of an inspiration route for its elevation profile. Its parts follow each other: the
gap between two parts adds no distance. A part without elevations (stored as 0 everywhere) is
left out when other parts have them.
"""

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from move.db.models import InspirationRoute
from move.db.queries.plan_days import horizontal_length_m
from move.db.queries.plan_profile import ProfilePoint

# Distance from the start: the sum of the geodesic steps between the points (as plan_profile).
# MATERIALIZED: otherwise the heights of a part are looked up again for each of its points.
PART_POINTS = text("""
WITH parts AS MATERIALIZED (
    SELECT part.path[1] AS part, part.geom AS line,
           ST_NumGeometries(route) = 1 OR ST_ZMin(part.geom) <> 0 OR ST_ZMax(part.geom) <> 0
               AS has_elevation
    FROM inspiration_routes, ST_Dump(route) AS part WHERE id = :inspiration_id
), points AS (
    SELECT part, has_elevation, dump.path[1] AS index, dump.geom AS geom
    FROM parts, ST_DumpPoints(line) AS dump
), steps AS (
    SELECT part, has_elevation, index, geom, COALESCE(ST_Distance(geography(geom),
           geography(LAG(geom) OVER (PARTITION BY part ORDER BY index))), 0) AS step_m
    FROM points
), measured AS (
    SELECT part, has_elevation, index, geom,
           SUM(step_m) OVER (ORDER BY part, index) AS distance_m
    FROM steps
)
SELECT distance_m, ST_Z(geom), ST_Y(geom), ST_X(geom)
FROM measured WHERE has_elevation ORDER BY part, index
""")


def inspiration_profile_points(session: Session, inspiration_id: int) -> list[ProfilePoint]:
    """The points of the parts with elevations, with their distance from the start."""
    rows = session.execute(PART_POINTS, {"inspiration_id": inspiration_id})
    return [ProfilePoint(inspiration_id, *row) for row in rows]


def inspiration_length_m(session: Session, inspiration_id: int) -> float:
    """The length over the ground of all parts, without the gaps."""
    query = select(horizontal_length_m(InspirationRoute.route))
    return session.scalar(query.where(InspirationRoute.id == inspiration_id))
