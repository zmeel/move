"""Show an inspiration route in a plan, or take it out again. What a plan shows, everyone who
sees the plan sees; the collection itself stays private to its owner.

You show routes of your own; you take out your own, or any route of a plan you made.
"""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from move.db.queries.inspiration import (
    hide_from_plan,
    own_inspiration,
    plan_inspiration,
    show_in_plan,
)
from move.web.auth import verify_csrf
from move.web.dependencies import FormFields
from move.web.plan_access import HTTP_FORBIDDEN, HTTP_NOT_FOUND, OnPlan, PlanRequest
from move.web.route_subjects import may_change_route
from move.web.routes.plan_items import return_day, to_day, to_plan
from move.web.viewer import current_viewer

SECTION = "#inspiration"
NOT_YOURS = "Alleen van wie de inspiratieroute is, of de maker van de tocht, mag dit."

router = APIRouter(
    prefix="/plans/{plan_id}/inspiration",
    dependencies=[Depends(current_viewer), Depends(verify_csrf)],
)


def back(on: PlanRequest, form: dict[str, str]) -> Response:
    """To the section on the page the form came from: the day (field day_id) or the plan."""
    day = return_day(on, form)
    return to_plan(on.plan.id, SECTION) if day is None else to_day(on.plan.id, day.id, SECTION)


@router.post("/show")
def show(on: OnPlan, form: FormFields) -> Response:
    """Show a route of the viewer's own collection (field inspiration_id) in the plan."""
    raw_id = form.get("inspiration_id", "")
    user_id = on.viewer.user_id
    route = own_inspiration(on.session, int(raw_id), user_id) if raw_id.isdecimal() else None
    if route is None:
        raise HTTPException(HTTP_NOT_FOUND, "Deze inspiratieroute bestaat niet.")
    show_in_plan(on.session, on.plan.id, route.id)
    on.session.commit()
    return back(on, form)


@router.post("/{inspiration_id}/hide")
def hide(on: OnPlan, inspiration_id: int, form: FormFields) -> Response:
    """Take a route out of the plan; it stays in the collection of its owner."""
    route = plan_inspiration(on.session, on.plan.id, inspiration_id)
    if route is not None:  # someone else may have taken it out just now
        if not may_change_route(on, route.owner_user_id):
            raise HTTPException(HTTP_FORBIDDEN, NOT_YOURS)
        hide_from_plan(on.session, on.plan.id, inspiration_id)
        on.session.commit()
    return back(on, form)
