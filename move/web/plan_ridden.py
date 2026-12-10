"""Which days of a plan have been ridden, and by which workouts, as the plan page shows it.

Only workouts the viewer may see count: sharing a plan does not share anyone's workouts.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from move.db.queries.plan_ridden import (
    RiddenWorkout,
    day_coverages,
    ridden_workouts,
    route_overlaps,
)
from move.planning.ridden import FULLY_RIDDEN_SHARE, RouteOverlap, is_ridden
from move.web.formatting import distance_km_text
from move.web.templating import local_time
from move.web.viewer import Viewer, visible_account_ids

PERCENT = 100


@dataclass(frozen=True)
class RiddenDay:
    """How much of a day was ridden, as text, and the workouts that rode it."""

    is_complete: bool
    status_text: str
    workouts: list[tuple[int, str]]  # (workout id, label)


def ridden_matches(session: Session, plan_id: int, viewer: Viewer) -> list[RouteOverlap]:
    """The overlaps of the viewer's workouts with the plan that count as riding a day."""
    overlaps = route_overlaps(session, plan_id, visible_account_ids(viewer, session))
    return [overlap for overlap in overlaps if is_ridden(overlap)]


def workout_label(workout: RiddenWorkout) -> str:
    """'12-05-2027 08:30 · Fietsen · 84,21 km · Jan' (without distance if it is unknown)."""
    parts = [local_time(workout.start_time), workout.sport_name]
    if workout.distance_m:
        parts.append(distance_km_text(workout.distance_m))
    return " · ".join([*parts, workout.account_name])


def status_text(coverage: float) -> str:
    """'Gereden (92%)' or, below 80%, 'Deels gereden (35%)'."""
    label = "Gereden" if coverage >= FULLY_RIDDEN_SHARE else "Deels gereden"
    return f"{label} ({round(coverage * PERCENT)}%)"


def ridden_days(session: Session, matches: list[RouteOverlap]) -> dict[int, RiddenDay]:
    """Per day that was ridden: whether completely, the text and the workouts."""
    workouts = ridden_workouts(session, {match.workout_id for match in matches})
    days = {}
    for day_id, coverage in day_coverages(session, matches).items():
        labels = [
            (match.workout_id, workout_label(workouts[match.workout_id]))
            for match in matches
            if match.day_id == day_id
        ]
        days[day_id] = RiddenDay(coverage >= FULLY_RIDDEN_SHARE, status_text(coverage), labels)
    return days
