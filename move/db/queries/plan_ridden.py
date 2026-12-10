"""Workouts that overlap the days of a plan, measured in PostGIS.

Each day's route gets a zone of RIDDEN_BUFFER_M around it (a geography buffer, so in metres).
The GiST index on workouts.route finds the workouts that touch a zone; for those the length of
the workout inside the zone is estimated from evenly spaced samples. Which of them count is
decided in move.planning.ridden.
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from move.db.models import Account, SportType, Workout
from move.db.queries.workout_list import base_query
from move.planning.ridden import MIN_DAY_SHARE, RIDDEN_BUFFER_M, RouteOverlap

# The workout is sampled every SAMPLE_SPACING_M (at most MAX_SAMPLES points); the share of
# samples inside the zone is the share of the workout on the route. Points in a polygon are
# quick to test; an exact line-polygon overlay is slow on long tracks and, in GEOS 3.9, returns
# nothing for a perfectly east-west line.
SAMPLE_SPACING_M = 25.0  # half the zone's width
MAX_SAMPLES = 4000
# The zone is built from the day's route simplified to about 5 m: a much smaller polygon, and
# a negligible change next to the 50 m width. MATERIALIZED makes PostgreSQL build it only once.
ZONE_SIMPLIFY_DEG = 0.00005
# Lengths on the sphere (use_spheroid false): about 0.3% off, many times faster on long tracks.
# Each step is MATERIALIZED, so PostgreSQL computes it once instead of once per reference.
OVERLAPS = text("""
WITH days AS MATERIALIZED (
    SELECT id AS day_id, ST_Length(geography(ST_Force2D(route)), false) AS day_m,
           ST_Buffer(geography(ST_Simplify(ST_Force2D(route), :simplify_deg)), :buffer_m)::geometry
               AS zone
    FROM plan_days
    WHERE plan_id = :plan_id
), candidates AS MATERIALIZED (
    SELECT days.day_id, workout.id AS workout_id,
           ST_Length(geography(workout.route), false) AS workout_m
    FROM days
    JOIN workouts AS workout
      ON workout.route && days.zone AND ST_Intersects(days.zone, workout.route)
    WHERE CAST(:account_ids AS integer[]) IS NULL
       OR workout.account_id = ANY(CAST(:account_ids AS integer[]))
)
SELECT candidates.day_id, days.day_m, candidates.workout_id, candidates.workout_m,
       candidates.workout_m * (
           SELECT ST_NumGeometries(ST_Intersection(samples, days.zone))::float
                  / ST_NumGeometries(samples)
           FROM ST_LineInterpolatePoints(workout.route, LEAST(1.0, GREATEST(
                    :spacing_m / candidates.workout_m, 1.0 / :max_samples))) AS samples
       )
FROM candidates
JOIN days ON days.day_id = candidates.day_id
JOIN workouts AS workout ON workout.id = candidates.workout_id
WHERE candidates.workout_m > 0 AND candidates.workout_m >= :min_day_share * days.day_m
ORDER BY workout.start_time, candidates.day_id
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
    session: Session, plan_id: int, account_ids: frozenset[int] | None
) -> list[RouteOverlap]:
    """Workouts (of these accounts; None: all) touching a day long enough to count, by start."""
    accounts = None if account_ids is None else sorted(account_ids)
    parameters = {"plan_id": plan_id, "buffer_m": RIDDEN_BUFFER_M, "account_ids": accounts}
    parameters |= {"spacing_m": SAMPLE_SPACING_M, "max_samples": MAX_SAMPLES}
    # A workout shorter than MIN_DAY_SHARE of the day can never count: skip sampling it.
    parameters |= {"simplify_deg": ZONE_SIMPLIFY_DEG, "min_day_share": MIN_DAY_SHARE}
    return [RouteOverlap(*row) for row in session.execute(OVERLAPS, parameters)]


def ridden_workouts(session: Session, workout_ids: set[int]) -> dict[int, RiddenWorkout]:
    """Date, sport, distance and account of these workouts."""
    query = base_query(
        Workout.id, Workout.start_time, SportType.name_nl, Workout.distance_m, Account.display_name
    ).where(Workout.id.in_(sorted(workout_ids)))
    return {row[0]: RiddenWorkout(*row) for row in session.execute(query)}


def workout_lines(session: Session, workout_ids: set[int], tolerance_deg: float) -> dict[int, str]:
    """A simplified GeoJSON line per workout, for the map of the plan."""
    simplified = func.ST_AsGeoJSON(func.ST_SimplifyPreserveTopology(Workout.route, tolerance_deg))
    query = select(Workout.id, simplified).where(Workout.id.in_(sorted(workout_ids)))
    return {workout_id: line for workout_id, line in session.execute(query)}
