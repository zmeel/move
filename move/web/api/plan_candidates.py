"""JSON of the workouts near a plan that a person may add to a day by hand: per day for the
list under it, and for the whole plan for the overlay on the map.

Only workouts the viewer may see are offered; those already shown with the day (for the
overlay: with any day), added or hidden are left out.
"""

from fastapi import APIRouter, Depends

from move.db.queries.plan_candidates import nearby_workouts
from move.db.queries.plan_day_workouts import day_links
from move.db.queries.plan_days import day_rows
from move.db.queries.plan_ridden import ridden_workouts, workout_lines
from move.planning.day_workouts import candidates, overlay_candidates
from move.planning.ridden import RouteOverlap
from move.web.api.plans import lat_lon_pairs
from move.web.dependencies import DatabaseSession
from move.web.plan_access import VisiblePlan
from move.web.plan_page import km_text
from move.web.plan_ridden import workout_label
from move.web.routes.plan_items import DayOfPlan
from move.web.viewer import VisibleAccounts, current_viewer

# About 10 m: enough to recognise a ride among others, and a light answer for 30 of them.
CANDIDATE_SIMPLIFY_DEG = 0.0001

router = APIRouter(prefix="/api/plans", tags=["plans"], dependencies=[Depends(current_viewer)])


def on_route_text(on_route_m: float) -> str:
    """'3,2 km op de route', or 'niet op de route' when it never came within the zone."""
    return f"{km_text(on_route_m)} op de route" if on_route_m > 0 else "niet op de route"


def linked_workout_ids(
    session: DatabaseSession, plan_id: int, day_id: int, account_ids: frozenset[int] | None
) -> set[int]:
    """The workouts already added to or hidden from this day."""
    links = day_links(session, plan_id, account_ids)
    return {link.workout_id for link in links if link.day_id == day_id}


def candidate_features(
    session: DatabaseSession, offered: list[RouteOverlap], account_ids: frozenset[int] | None
) -> list[dict]:
    """The offered workouts with their label, part on the route, day and simplified line."""
    ids = {item.workout_id for item in offered}
    workouts = ridden_workouts(session, ids)
    lines = workout_lines(session, ids, account_ids, CANDIDATE_SIMPLIFY_DEG)
    return [
        {"id": item.workout_id, "label": workout_label(workouts[item.workout_id]),
         "on_route": on_route_text(item.on_route_m), "day_id": item.day_id,
         "coordinates": lat_lon_pairs(lines[item.workout_id])}
        for item in offered
        if item.workout_id in workouts and item.workout_id in lines
    ]  # fmt: skip


@router.get("/{plan_id}/days/{day_id}/candidates")
def day_candidates(
    session: DatabaseSession, plan: VisiblePlan, day: DayOfPlan, account_ids: VisibleAccounts
) -> dict:
    """Workouts within reach of the day that are not shown with it, the most on the route first."""
    linked = linked_workout_ids(session, plan.id, day.id, account_ids)
    offered = candidates(nearby_workouts(session, [day.id], account_ids), linked)
    return {"workouts": candidate_features(session, offered, account_ids)}


@router.get("/{plan_id}/candidates")
def plan_candidates(
    session: DatabaseSession, plan: VisiblePlan, account_ids: VisibleAccounts
) -> dict:
    """Workouts near the plan that no day shows yet, each with the day it lay most on."""
    day_ids = [row.id for row in day_rows(session, plan.id)]
    linked = {link.workout_id for link in day_links(session, plan.id, account_ids)}
    offered = overlay_candidates(nearby_workouts(session, day_ids, account_ids), linked)
    return {"workouts": candidate_features(session, offered, account_ids)}
