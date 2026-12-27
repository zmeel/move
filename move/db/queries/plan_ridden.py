"""Workouts that overlap the days of a plan, measured in PostGIS.

Each day's route gets a zone of RIDDEN_BUFFER_M around it (a geography buffer, so in metres).
The GiST index on workouts.route finds the workouts that touch a zone; for those the length of
the workout inside the zone is estimated from evenly spaced samples. Which of them count is
decided in move.planning.ridden. How much of a day they cover together is measured from the
day's side: the share of samples of the day near any of them, so overlapping rides count once.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from move.db.models import Account, SportType, Workout
from move.db.queries.route_samples import samples_along
from move.db.queries.workout_list import base_query
from move.planning.day_workouts import DayWorkout
from move.planning.ridden import MIN_DAY_SHARE, MIN_WORKOUT_SHARE, RIDDEN_BUFFER_M, RouteOverlap

# The workout is sampled every SAMPLE_SPACING_M (in metres, whatever the direction:
# route_samples.py; at most MAX_SAMPLES points); the share of samples inside the zone is the
# share of the workout on the route. Points in a polygon are quick to test; an exact line-polygon
# overlay is slow on long tracks and, in GEOS 3.9, returns nothing for a perfectly east-west line.
# Near home hundreds of workouts touch the zone, and few follow the route. So first a few samples
# per workout, also in metres: one with fewer than LIKELY_SHARE of them on the route is left out.
# FIRST_SAMPLES_MARGIN is wide: a share from 50 samples was at most 0.08 off (docs/performance.md).
FIRST_SAMPLES = 50
FIRST_SAMPLES_MARGIN = 0.2
LIKELY_SHARE = MIN_WORKOUT_SHARE - FIRST_SAMPLES_MARGIN
SAMPLE_SPACING_M = 25.0  # half the zone's width
MAX_SAMPLES = 4000
# The zone is built from the day's route simplified to about 5 m: a much smaller polygon, and
# a negligible change next to the 50 m width. MATERIALIZED makes PostgreSQL build it only once.
ZONE_SIMPLIFY_DEG = 0.00005
# Lengths on the sphere (use_spheroid false): about 0.3% off, many times faster on long tracks.
# Each step is MATERIALIZED, so PostgreSQL computes it once instead of once per reference.
WORKOUT_SAMPLES = samples_along(
    "workout.route_light",
    "LEAST(1.0, GREATEST(:spacing_m / likely.workout_m, 1.0 / :max_samples))",
)
OVERLAPS = text(f"""
WITH days AS MATERIALIZED (
    SELECT id AS day_id, ST_Length(geography(ST_Force2D(route)), false) AS day_m,
           ST_Buffer(geography(ST_Simplify(ST_Force2D(route), :simplify_deg)), :buffer_m)::geometry
               AS zone
    FROM plan_days
    WHERE plan_id = :plan_id AND (CAST(:day_id AS integer) IS NULL OR id = :day_id)
), near AS MATERIALIZED (
    SELECT days.day_id, workout.id AS workout_id
    FROM days
    JOIN workouts AS workout ON workout.route && days.zone
    WHERE CAST(:account_ids AS integer[]) IS NULL
       OR workout.account_id = ANY(CAST(:account_ids AS integer[]))
), sampled AS MATERIALIZED (
    SELECT id AS workout_id, ST_Length(geography(route_light), false) AS workout_m,
           {samples_along("route_light", "1.0 / :first_samples")} AS first_samples
    FROM workouts WHERE id IN (SELECT workout_id FROM near)
), likely AS MATERIALIZED (
    SELECT near.day_id, near.workout_id, sampled.workout_m
    FROM days
    JOIN near ON near.day_id = days.day_id
    JOIN sampled ON sampled.workout_id = near.workout_id
    WHERE sampled.workout_m > 0 AND sampled.workout_m >= :min_day_share * days.day_m
      AND ST_NumGeometries(ST_Intersection(sampled.first_samples, days.zone))
          >= :likely_share * :first_samples
)
SELECT likely.day_id, days.day_m, likely.workout_id, likely.workout_m,
       likely.workout_m * (
           SELECT ST_NumGeometries(ST_Intersection(samples, days.zone))::float
                  / ST_NumGeometries(samples)
           FROM {WORKOUT_SAMPLES} AS samples
       )
FROM likely
JOIN days ON days.day_id = likely.day_id
JOIN workouts AS workout ON workout.id = likely.workout_id
ORDER BY workout.start_time, likely.day_id
""")


# Per day: samples of the day's route every SAMPLE_SPACING_M, and the share of them within
# RIDDEN_BUFFER_M of any workout that rode the day. Distances are planar in the UTM zone of the
# day (32600 + zone north of the equator, 32700 + zone south): exact to well under 1% near the
# route, and many times faster than buffering the workouts or measuring on the sphere.
DAY_COVERAGE = text("""
WITH days AS MATERIALIZED (
    SELECT day.id AS day_id, ST_Force2D(day.route) AS route,
           ST_Length(geography(ST_Force2D(day.route)), false) AS day_m,
           CASE WHEN ST_Y(ST_Centroid(day.route)) >= 0 THEN 32600 ELSE 32700 END
               + floor((ST_X(ST_Centroid(day.route)) + 180) / 6)::integer + 1 AS utm_srid
    FROM plan_days AS day
    WHERE day.id = ANY(CAST(:day_ids AS integer[]))
), matched AS MATERIALIZED (
    SELECT pair.day_id,
           ST_Transform(ST_Simplify(workout.route_light, :simplify_deg), days.utm_srid)
               AS line
    FROM unnest(CAST(:day_ids AS integer[]), CAST(:workout_ids AS integer[]))
         AS pair(day_id, workout_id)
    JOIN workouts AS workout ON workout.id = pair.workout_id
    JOIN days ON days.day_id = pair.day_id
), samples AS MATERIALIZED (
    SELECT days.day_id, ST_Transform(sample.geom, days.utm_srid) AS point
    FROM days
    CROSS JOIN LATERAL ST_DumpPoints(CAST(ST_LineInterpolatePoints(geography(days.route),
               LEAST(1.0, GREATEST(:spacing_m / days.day_m, 1.0 / :max_samples)), true)
               AS geometry)) AS sample
    WHERE days.day_m > 0
)
SELECT samples.day_id, avg(CAST(EXISTS (
           SELECT 1 FROM matched
           WHERE matched.day_id = samples.day_id
             AND ST_DWithin(matched.line, samples.point, :buffer_m)
       ) AS integer))
FROM samples
GROUP BY samples.day_id
""")


@dataclass(frozen=True)
class RiddenWorkout:
    """What the plan shows of a workout that rode it."""

    id: int
    start_time: datetime
    sport_name: str
    distance_m: float | None
    account_name: str


def route_overlaps(
    session: Session,
    plan_id: int,
    account_ids: frozenset[int] | None,
    day_id: int | None = None,
) -> list[RouteOverlap]:
    """Workouts (of these accounts; None: all) touching a day long enough to count, by start.

    With day_id only that day of the plan is searched.
    """
    accounts = None if account_ids is None else sorted(account_ids)
    parameters = {"plan_id": plan_id, "day_id": day_id, "account_ids": accounts}
    parameters["buffer_m"] = RIDDEN_BUFFER_M
    parameters |= {"spacing_m": SAMPLE_SPACING_M, "max_samples": MAX_SAMPLES}
    # A workout shorter than MIN_DAY_SHARE of the day can never count: skip sampling it.
    parameters |= {"simplify_deg": ZONE_SIMPLIFY_DEG, "min_day_share": MIN_DAY_SHARE}
    parameters |= {"likely_share": LIKELY_SHARE, "first_samples": FIRST_SAMPLES}
    return [RouteOverlap(*row) for row in session.execute(OVERLAPS, parameters)]


def day_coverages(
    session: Session, matches: Sequence[RouteOverlap | DayWorkout]
) -> dict[int, float]:
    """The share (0..1) of each day within RIDDEN_BUFFER_M of the workouts shown with it."""
    if not matches:
        return {}
    parameters = {
        "day_ids": [match.day_id for match in matches],
        "workout_ids": [match.workout_id for match in matches],
        "buffer_m": RIDDEN_BUFFER_M,
        "simplify_deg": ZONE_SIMPLIFY_DEG,
        "spacing_m": SAMPLE_SPACING_M,
        "max_samples": MAX_SAMPLES,
    }
    return {day_id: float(share) for day_id, share in session.execute(DAY_COVERAGE, parameters)}


def ridden_workouts(session: Session, workout_ids: set[int]) -> dict[int, RiddenWorkout]:
    """Date, sport, distance and account of these workouts."""
    query = base_query(
        Workout.id, Workout.start_time, SportType.name_nl, Workout.distance_m, Account.display_name
    ).where(Workout.id.in_(sorted(workout_ids)))
    return {row[0]: RiddenWorkout(*row) for row in session.execute(query)}


def workout_lines(
    session: Session,
    workout_ids: set[int],
    account_ids: frozenset[int] | None,
    tolerance_deg: float,
) -> dict[int, str]:
    """A simplified GeoJSON line per workout of these accounts (None: all), for the plan's map."""
    simplified = func.ST_AsGeoJSON(func.ST_SimplifyPreserveTopology(Workout.route, tolerance_deg))
    query = select(Workout.id, simplified).where(
        Workout.id.in_(sorted(workout_ids)), Workout.route.is_not(None)
    )
    if account_ids is not None:
        query = query.where(Workout.account_id.in_(sorted(account_ids)))
    return {workout_id: line for workout_id, line in session.execute(query)}
