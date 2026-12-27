"""Which inspiration routes come near the days of a plan, measured in PostGIS.

A zone of NEARBY_M around each day (a geography buffer, so in metres) of the day's route
simplified to about 100 m, which is nothing next to 10 km. The part of an inspiration route in
any zone is estimated from evenly spaced samples of each of its parts, on the ellipsoid: a route
can cross many degrees of latitude (route_samples.py).
"""

from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

NEARBY_M = 10_000.0
NEARBY_SIMPLIFY_DEG = 0.001  # about 100 m
SAMPLE_SPACING_M = 250.0
MAX_SAMPLES = 2000

CHOICES = text("""
WITH zones AS MATERIALIZED (
    SELECT ST_Buffer(geography(ST_Simplify(ST_Force2D(route), :simplify_deg)), :nearby_m)::geometry
               AS zone
    FROM plan_days
    WHERE plan_id = :plan_id AND (CAST(:day_id AS integer) IS NULL OR id = :day_id)
), choices AS MATERIALIZED (
    SELECT inspiration.id, inspiration.name, inspiration.note, inspiration.source_url,
           inspiration.owner_user_id, owner.username, inspiration.ascent_m,
           link.plan_id IS NOT NULL AS is_shown, ST_Force2D(inspiration.route) AS line,
           ST_Length(geography(ST_Force2D(inspiration.route))) AS distance_m,
           ST_NumGeometries(inspiration.route) AS part_count
    FROM inspiration_routes AS inspiration
    LEFT JOIN plan_inspirations AS link
      ON link.inspiration_id = inspiration.id AND link.plan_id = :plan_id
    LEFT JOIN users AS owner ON owner.id = inspiration.owner_user_id
    WHERE inspiration.owner_user_id IS NOT DISTINCT FROM CAST(:user_id AS integer)
       OR link.plan_id IS NOT NULL
), parts AS MATERIALIZED (
    SELECT id, part.geom AS line, ST_Length(geography(part.geom)) AS part_m,
           GREATEST(:spacing_m, distance_m / :max_samples) AS spacing_m
    FROM choices, ST_Dump(line) AS part
    WHERE EXISTS (SELECT 1 FROM zones WHERE ST_Intersects(zone, part.geom))
), nearby AS (
    SELECT id, SUM(part_m * (
        SELECT avg(CAST(EXISTS (
                   SELECT 1 FROM zones WHERE ST_Intersects(zone, sample.geom)
               ) AS integer))
        FROM ST_DumpPoints(CAST(ST_LineInterpolatePoints(
                 geography(line), LEAST(1.0, spacing_m / part_m), true) AS geometry)) AS sample
    )) AS part_nearby_m
    FROM parts WHERE part_m > 0 GROUP BY id
)
SELECT id, name, note, source_url, owner_user_id, username, distance_m, ascent_m, part_count,
       is_shown, COALESCE(part_nearby_m, 0) AS nearby_m
FROM choices LEFT JOIN nearby USING (id)
ORDER BY nearby_m DESC, name, id
""")


@dataclass(frozen=True)
class InspirationChoice:
    """A route the plan shows, or one from the viewer's collection it could show."""

    id: int
    name: str
    note: str
    source_url: str
    owner_user_id: int | None
    owner_name: str | None  # None: the admin
    distance_m: float
    ascent_m: float | None
    part_count: int  # the stages joined into it
    is_shown: bool
    nearby_m: float  # how much of it lies within NEARBY_M of the days


def inspiration_choices(
    session: Session, plan_id: int, user_id: int | None, day_id: int | None = None
) -> list[InspirationChoice]:
    """The routes the plan shows and those of the viewer, the longest part nearby first.

    With day_id only the distance to that day counts.
    """
    parameters = {"plan_id": plan_id, "user_id": user_id, "day_id": day_id, "nearby_m": NEARBY_M}
    parameters |= {"simplify_deg": NEARBY_SIMPLIFY_DEG, "spacing_m": SAMPLE_SPACING_M}
    parameters["max_samples"] = MAX_SAMPLES
    return [InspirationChoice(*row) for row in session.execute(CHOICES, parameters)]
