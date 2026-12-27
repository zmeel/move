"""Workouts near the days of a plan that were not found as riding them: candidates to add.

A zone of NEARBY_M around each day's route (simplified to about 100 m, which is nothing next to
2 km) finds them through the GiST index on workouts.route. Their part on the route is measured
as in plan_ridden: samples every SAMPLE_SPACING_M, the share inside the RIDDEN_BUFFER_M zone.
Workouts that do not touch that zone are not sampled at all.
"""

from sqlalchemy import text
from sqlalchemy.orm import Session

from move.db.queries.plan_ridden import MAX_SAMPLES, SAMPLE_SPACING_M, ZONE_SIMPLIFY_DEG
from move.db.queries.route_samples import samples_along
from move.planning.day_workouts import NEARBY_M
from move.planning.ridden import RIDDEN_BUFFER_M, RouteOverlap

NEARBY_SIMPLIFY_DEG = 0.001  # about 100 m

WORKOUT_SAMPLES = samples_along(
    "nearby.route", "LEAST(1.0, GREATEST(:spacing_m / nearby.workout_m, 1.0 / :max_samples))"
)
NEARBY = text(f"""
WITH days AS MATERIALIZED (
    SELECT id AS day_id, position, ST_Length(geography(ST_Force2D(route)), false) AS day_m,
           ST_Buffer(geography(ST_Simplify(ST_Force2D(route), :nearby_simplify_deg)),
                     :nearby_m)::geometry AS nearby_zone,
           ST_Buffer(geography(ST_Simplify(ST_Force2D(route), :simplify_deg)), :buffer_m)::geometry
               AS zone
    FROM plan_days
    WHERE id = ANY(CAST(:day_ids AS integer[]))
), nearby AS MATERIALIZED (
    SELECT days.day_id, workout.id AS workout_id, workout.route_light AS route,
           ST_Length(geography(workout.route_light), false) AS workout_m,
           ST_Intersects(days.zone, workout.route_light) AS touches_route
    FROM days
    JOIN workouts AS workout
      ON workout.route && days.nearby_zone AND ST_Intersects(days.nearby_zone, workout.route_light)
    WHERE CAST(:account_ids AS integer[]) IS NULL
       OR workout.account_id = ANY(CAST(:account_ids AS integer[]))
)
SELECT days.day_id, days.day_m, nearby.workout_id, nearby.workout_m,
       CASE WHEN nearby.touches_route AND nearby.workout_m > 0 THEN nearby.workout_m * (
           SELECT ST_NumGeometries(ST_Intersection(samples, days.zone))::float
                  / ST_NumGeometries(samples)
           FROM {WORKOUT_SAMPLES} AS samples
       ) ELSE 0 END
FROM nearby
JOIN days ON days.day_id = nearby.day_id
ORDER BY days.position, nearby.workout_id
""")


def nearby_workouts(
    session: Session, day_ids: list[int], account_ids: frozenset[int] | None
) -> list[RouteOverlap]:
    """Workouts of these accounts (None: all) within NEARBY_M of each day, with their part on it.

    A workout near two days comes once per day.
    """
    accounts = None if account_ids is None else sorted(account_ids)
    parameters = {"day_ids": day_ids, "account_ids": accounts, "nearby_m": NEARBY_M}
    parameters |= {"nearby_simplify_deg": NEARBY_SIMPLIFY_DEG, "simplify_deg": ZONE_SIMPLIFY_DEG}
    parameters |= {"buffer_m": RIDDEN_BUFFER_M, "spacing_m": SAMPLE_SPACING_M}
    parameters["max_samples"] = MAX_SAMPLES
    return [RouteOverlap(*row) for row in session.execute(NEARBY, parameters)]
