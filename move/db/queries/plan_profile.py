"""The points of a plan's routes for an elevation profile: distance along the day and height."""

from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

# Distance from the start of the day: the sum of the geodesic steps between the points.
PROFILE_POINTS = text("""
WITH points AS (
    SELECT day.id AS day_id, day.position, (dump).path[1] AS index, (dump).geom AS geom
    FROM plan_days AS day, ST_DumpPoints(day.route) AS dump
    WHERE day.plan_id = :plan_id AND day.has_elevation
), steps AS (
    SELECT day_id, position, index, geom,
           COALESCE(ST_Distance(geography(geom), geography(LAG(geom) OVER (
               PARTITION BY day_id ORDER BY index))), 0) AS step_m
    FROM points
)
SELECT day_id,
       SUM(step_m) OVER (PARTITION BY day_id ORDER BY index) AS distance_m,
       ST_Z(geom) AS elevation_m, ST_Y(geom) AS lat, ST_X(geom) AS lon
FROM steps
ORDER BY position, index
""")


@dataclass(frozen=True)
class ProfilePoint:
    """A point of a route: day, metres from the day's start, elevation and place."""

    day_id: int
    distance_m: float
    elevation_m: float
    lat: float
    lon: float


def profile_points(session: Session, plan_id: int) -> list[ProfilePoint]:
    """Every point of the days that have real elevations, in route order."""
    rows = session.execute(PROFILE_POINTS, {"plan_id": plan_id})
    return [ProfilePoint(*row) for row in rows]
