"""When a day of a plan is split: which part each workout added to or hidden from it belongs to.

Each workout is sampled every SAMPLE_SPACING_M (as in plan_ridden); the samples within
RIDDEN_BUFFER_M of each part are counted. The decision is made in move.planning.day_workouts.
"""

from sqlalchemy import text
from sqlalchemy.orm import Session

from move.db.models import PlanDayWorkout
from move.db.queries.plan_ridden import MAX_SAMPLES, SAMPLE_SPACING_M, ZONE_SIMPLIFY_DEG
from move.planning.day_workouts import LinkOnParts, parts_for_link
from move.planning.ridden import RIDDEN_BUFFER_M

# Distances on the sphere (use_spheroid false), as elsewhere in the plan queries; the samples on
# the ellipsoid (true), for the reason in route_samples.py.
LINKS_ON_PARTS = text("""
WITH parts AS MATERIALIZED (
    SELECT id AS day_id, geography(ST_Force2D(route)) AS line,
           ST_Buffer(geography(ST_Simplify(ST_Force2D(route), :simplify_deg)), :buffer_m)::geometry
               AS zone
    FROM plan_days
    WHERE id IN (:first_id, :second_id)
), links AS MATERIALIZED (
    SELECT link.workout_id, link.kind, geography(ST_Force2D(workout.route)) AS line,
           CAST(ST_LineInterpolatePoints(geography(ST_Force2D(workout.route)), LEAST(1.0,
                GREATEST(:spacing_m / NULLIF(ST_Length(geography(workout.route), false), 0),
                         1.0 / :max_samples)), true) AS geometry) AS samples
    FROM plan_day_workouts AS link
    JOIN workouts AS workout ON workout.id = link.workout_id
    WHERE link.plan_day_id = :first_id AND workout.route IS NOT NULL
)
SELECT links.workout_id, links.kind, parts.day_id,
       ST_NumGeometries(ST_Intersection(links.samples, parts.zone)),
       ST_Distance(links.line, parts.line, false)
FROM links
CROSS JOIN parts
""")


def link_on_parts(
    workout_id: int, kind: str, parts: dict[int, tuple[int, float]], first_id: int, second_id: int
) -> LinkOnParts:
    """One choice with its (samples on the part, distance in m) for both parts."""
    (on_first, first_distance_m), (on_second, second_distance_m) = parts[first_id], parts[second_id]
    return LinkOnParts(workout_id, kind, on_first, on_second, first_distance_m, second_distance_m)


def links_on_parts(session: Session, first_id: int, second_id: int) -> list[LinkOnParts]:
    """The choices of the first part (the day before the split), measured on both parts."""
    parameters = {"first_id": first_id, "second_id": second_id, "buffer_m": RIDDEN_BUFFER_M}
    parameters |= {"simplify_deg": ZONE_SIMPLIFY_DEG, "spacing_m": SAMPLE_SPACING_M}
    parameters["max_samples"] = MAX_SAMPLES
    measured: dict[tuple[int, str], dict[int, tuple[int, float]]] = {}
    for workout_id, kind, day_id, samples, distance_m in session.execute(
        LINKS_ON_PARTS, parameters
    ):
        measured.setdefault((workout_id, kind), {})[day_id] = (samples, distance_m)
    return [
        link_on_parts(workout_id, kind, parts, first_id, second_id)
        for (workout_id, kind), parts in measured.items()
    ]


def split_links(session: Session, first_id: int, second_id: int) -> None:
    """Give the second part of a split day the choices that belong to it."""
    for link in links_on_parts(session, first_id, second_id):
        stays, moves = parts_for_link(link)
        row = session.get_one(PlanDayWorkout, (first_id, link.workout_id))
        if moves:
            session.add(PlanDayWorkout(plan_day_id=second_id, workout_id=link.workout_id,
                                       kind=row.kind, created_by=row.created_by,
                                       created_at=row.created_at))  # fmt: skip
        if not stays:
            session.delete(row)
    session.flush()
