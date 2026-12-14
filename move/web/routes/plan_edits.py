"""Bigger edits of a plan: split a day where its route was clicked (split mode on the plan's
map), join a day with the next one, delete several waypoints at once, and look up the surface
of a day again. Splitting and joining change routes: only the owner of the route (of both
days for a join) or of the plan does that; the routes from before go to the archive.
"""

from fastapi import APIRouter, Depends
from fastapi.responses import Response

from move.db.models.plan_archive import JOINED, SPLIT
from move.db.queries.plan_day_edits import lock_next_day
from move.db.queries.plan_surfaces import request_lookup
from move.db.queries.plan_waypoints import delete_waypoints
from move.planning.day_edits import DayEditError, join_with_next, split_day
from move.planning.route_archive import Archiving
from move.web.auth import flash, verify_csrf
from move.web.dependencies import FormFields
from move.web.plan_access import DayOfPlan, OnPlan
from move.web.plan_forms import WAYPOINT_PREFIX, parse_point, ticked_ids
from move.web.plan_uploads import waypoint_count_text
from move.web.route_subjects import NOT_YOURS_DAY, OwnedDay, may_change_route
from move.web.routes.plan_items import to_day, to_plan
from move.web.viewer import current_viewer

router = APIRouter(
    prefix="/plans/{plan_id}", dependencies=[Depends(current_viewer), Depends(verify_csrf)]
)


@router.post("/days/{day_id}/split")
def split(on: OnPlan, day: DayOfPlan, form: FormFields) -> Response:
    """Cut a day in two at the place clicked on its route, in split mode on the plan's map."""
    point = parse_point(form)
    refusal = None if point else "Klik op de route om hem te splitsen."
    if not may_change_route(on, day.route_owner_id):
        refusal = NOT_YOURS_DAY
    if refusal:
        flash(on.request, refusal, "error")
        return to_plan(on.plan.id, "#days")
    name = day.name  # the split renames the day to its first part
    try:
        split_day(on.session, day, point, Archiving(SPLIT, on.viewer.username))
    except DayEditError as error:
        flash(on.request, str(error), "error")
        return to_plan(on.plan.id, "#days")
    on.session.commit()
    flash(on.request, f"{name} gesplitst. Het tweede deel is de volgende dag.", "success")
    return to_plan(on.plan.id, "#days")


def back_from_join(on: OnPlan, day_id: int, form: FormFields) -> Response:
    """Back to the plan when the form came from its list of days, else to the page of the day."""
    if form.get("back") == "plan":
        return to_plan(on.plan.id, "#days")
    return to_day(on.plan.id, day_id)


@router.post("/days/{day_id}/join")
def join(on: OnPlan, day: OwnedDay, form: FormFields) -> Response:
    """Glue the next day to the end of this one, from the plan page or the page of the day."""
    second = lock_next_day(on.session, day)
    if second is not None and not may_change_route(on, second.route_owner_id):
        flash(on.request, NOT_YOURS_DAY, "error")
        return back_from_join(on, day.id, form)
    try:
        join_with_next(on.session, day, Archiving(JOINED, on.viewer.username))
    except DayEditError as error:
        flash(on.request, str(error), "error")
        return back_from_join(on, day.id, form)
    on.session.commit()
    flash(on.request, "Dagen samengevoegd.", "success")
    return back_from_join(on, day.id, form)


@router.post("/waypoint-selection/delete")
def delete_selected_waypoints(on: OnPlan, form: FormFields) -> Response:
    """Delete the ticked waypoints."""
    count = delete_waypoints(on.session, on.plan.id, ticked_ids(form, WAYPOINT_PREFIX))
    on.session.commit()
    if count == 0:
        flash(on.request, "Vink eerst de waypoints aan die weg moeten.", "error")
    else:
        flash(on.request, f"{waypoint_count_text(count)} verwijderd.", "success")
    return to_plan(on.plan.id, "#waypoints")


@router.post("/days/{day_id}/surface")
def look_up_surface_again(on: OnPlan, day: DayOfPlan) -> Response:
    """Ask the worker to look up the surface of the day's route again, within minutes."""
    request_lookup(on.session, day.id)
    on.session.commit()
    flash(
        on.request, "De ondergrond wordt opnieuw opgehaald. Dat duurt een paar minuten.", "success"
    )
    return to_day(on.plan.id, day.id)
