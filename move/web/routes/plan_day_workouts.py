"""Workouts chosen by hand for a day of a plan: add those found too far from the route, hide
those that were found but do not belong to the day, and undo either. Everyone who may see the
plan may do this, but only with workouts they may see themselves.
"""

from collections.abc import Mapping
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from move.db.queries.plan_day_workouts import remove_link, save_links, visible_workout_ids
from move.planning.day_workouts import ADDED, HIDDEN
from move.web.auth import flash, verify_csrf
from move.web.dependencies import FormFields
from move.web.plan_access import OnPlan, PlanRequest
from move.web.routes.plan_items import DayOfPlan, to_plan
from move.web.viewer import current_viewer, visible_account_ids

HTTP_NOT_FOUND = 404
WORKOUT_FIELD_PREFIX = "workout_"
MAX_WORKOUTS_PER_ADD = 50

router = APIRouter(
    prefix="/plans/{plan_id}/days/{day_id}/workouts",
    dependencies=[Depends(current_viewer), Depends(verify_csrf)],
)


def chosen_workout_ids(form: Mapping[str, str]) -> set[int]:
    """The ids of the ticked boxes 'workout_<id>'; at most MAX_WORKOUTS_PER_ADD."""
    names = [name for name in form if name.startswith(WORKOUT_FIELD_PREFIX)]
    numbers = [name.removeprefix(WORKOUT_FIELD_PREFIX) for name in names]
    return {int(number) for number in numbers[:MAX_WORKOUTS_PER_ADD] if number.isdecimal()}


def seen_by_viewer(on: PlanRequest, workout_ids: set[int]) -> set[int]:
    """Those of these workouts the viewer may see."""
    account_ids = visible_account_ids(on.viewer, on.session)
    return visible_workout_ids(on.session, workout_ids, account_ids)


def visible_workout(on: OnPlan, workout_id: int) -> int:
    """Dependency: a workout in the URL the viewer may see, else 404."""
    if not seen_by_viewer(on, {workout_id}):
        raise HTTPException(HTTP_NOT_FOUND, "Deze workout bestaat niet.")
    return workout_id


VisibleWorkout = Annotated[int, Depends(visible_workout)]


def workouts_text(count: int) -> str:
    """'1 workout' or '3 workouts'."""
    return f"{count} workout{'' if count == 1 else 's'}"


@router.post("")
def add_workouts(on: OnPlan, day: DayOfPlan, form: FormFields) -> Response:
    """Add the ticked workouts to the day."""
    workout_ids = seen_by_viewer(on, chosen_workout_ids(form))
    if not workout_ids:
        flash(on.request, "Kies eerst een of meer workouts.", "error")
        return to_plan(on.plan.id, "#days")
    save_links(on.session, day.id, workout_ids, ADDED, on.viewer.username)
    on.session.commit()
    flash(on.request, f"{workouts_text(len(workout_ids))} toegevoegd aan {day.name}.", "success")
    return to_plan(on.plan.id, "#days")


@router.post("/{workout_id}/remove")
def remove_workout(on: OnPlan, day: DayOfPlan, workout_id: VisibleWorkout) -> Response:
    """Take a workout that was added by hand off the day again."""
    remove_link(on.session, day.id, workout_id, ADDED)
    on.session.commit()
    return to_plan(on.plan.id, "#days")


@router.post("/{workout_id}/hide")
def hide_workout(on: OnPlan, day: DayOfPlan, workout_id: VisibleWorkout) -> Response:
    """Hide a workout that was found automatically but does not belong to the day."""
    save_links(on.session, day.id, {workout_id}, HIDDEN, on.viewer.username)
    on.session.commit()
    flash(on.request, f"Workout verborgen bij {day.name}.", "success")
    return to_plan(on.plan.id, "#days")


@router.post("/{workout_id}/restore")
def restore_workout(on: OnPlan, day: DayOfPlan, workout_id: VisibleWorkout) -> Response:
    """Show a hidden workout with the day again."""
    remove_link(on.session, day.id, workout_id, HIDDEN)
    on.session.commit()
    return to_plan(on.plan.id, "#days")
