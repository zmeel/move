"""The days and waypoints of a plan: add GPX files, rename, reorder and delete days, and
add, change and delete waypoints. Everyone who may see the plan may do this, except deleting a
day: only the owner of its route or of the plan does that, and its routes go to the archive.
"""

from collections.abc import Mapping
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse, Response

from move.db.models import PlanDay, PlanWaypoint
from move.db.models.plan_archive import DELETED
from move.db.queries.plan_day_edits import lock_day
from move.db.queries.plan_days import move_day, plan_day
from move.db.queries.plan_waypoints import add_waypoint, plan_waypoint
from move.planning.import_gpx import import_files
from move.planning.route_archive import Archiving, archive_whole_day
from move.web.auth import flash, verify_csrf
from move.web.dependencies import DatabaseSession, FormFields
from move.web.plan_access import DayOfPlan, OnPlan, PlanRequest, VisiblePlan
from move.web.plan_day_page import render_day
from move.web.plan_forms import MAX_DAY_NAME_LENGTH, parse_name, parse_waypoint_form
from move.web.plan_page import render_plan
from move.web.plan_uploads import flash_import_result, uploaded_files
from move.web.route_subjects import OwnedDay
from move.web.viewer import current_viewer

HTTP_SEE_OTHER = 303
HTTP_BAD_REQUEST = 400
HTTP_NOT_FOUND = 404
MOVES = {"up": -1, "down": 1}

router = APIRouter(
    prefix="/plans/{plan_id}", dependencies=[Depends(current_viewer), Depends(verify_csrf)]
)


def to_plan(plan_id: int, anchor: str) -> RedirectResponse:
    """Back to the plan, at the section that was changed."""
    return RedirectResponse(f"/plans/{plan_id}{anchor}", status_code=HTTP_SEE_OTHER)


def to_day(plan_id: int, day_id: int, anchor: str = "") -> RedirectResponse:
    """Back to the page of a day, where it is edited."""
    return RedirectResponse(f"/plans/{plan_id}/days/{day_id}{anchor}", status_code=HTTP_SEE_OTHER)


def waypoint_of(session: DatabaseSession, plan: VisiblePlan, waypoint_id: int) -> PlanWaypoint:
    """Dependency: a waypoint of the plan in the URL, else 404."""
    waypoint = plan_waypoint(session, plan.id, waypoint_id)
    if waypoint is None:
        raise HTTPException(HTTP_NOT_FOUND, "Dit waypoint bestaat niet.")
    return waypoint


WaypointOfPlan = Annotated[PlanWaypoint, Depends(waypoint_of)]


def return_day(on: PlanRequest, form: Mapping[str, str]) -> PlanDay | None:
    """The day whose page a form came from (hidden field day_id), if it is a day of this plan."""
    raw = form.get("day_id", "")
    return plan_day(on.session, on.plan.id, int(raw)) if raw.isdecimal() else None


def show_waypoint_errors(
    on: PlanRequest, errors: dict[str, str], form: dict, day: PlanDay | None
) -> Response:
    """The page the form came from again, with the new waypoint's errors and what was typed."""
    extra = {"errors": errors, "waypoint_form": form, "status_code": HTTP_BAD_REQUEST}
    if day is not None:
        return render_day(on, day, extra)
    return render_plan(on.request, on.session, on.viewer, on.plan, extra)


@router.post("/days")
async def add_days(on: OnPlan) -> Response:
    """Add the days and waypoints of one or more GPX files."""
    files = await uploaded_files(await on.request.form())
    if not files:
        flash(on.request, "Kies eerst een of meer GPX-bestanden.", "error")
        return to_plan(on.plan.id, "#days")
    result = import_files(on.session, on.plan.id, files, on.viewer.username, on.viewer.user_id)
    on.session.commit()
    flash_import_result(on.request, result)
    return to_plan(on.plan.id, "#days")


@router.post("/days/{day_id}/name")
def rename_day(on: OnPlan, day: DayOfPlan, form: FormFields) -> Response:
    """Give a day another name."""
    result = parse_name(form, MAX_DAY_NAME_LENGTH)
    if result.errors:
        flash(on.request, result.errors["name"], "error")
        return to_day(on.plan.id, day.id)
    day.name = result.values["name"]
    on.session.commit()
    return to_day(on.plan.id, day.id)


@router.post("/days/{day_id}/move")
def reorder_day(on: OnPlan, day: DayOfPlan, form: FormFields) -> Response:
    """Move a day one place up or down."""
    move_day(on.session, day, MOVES.get(form.get("direction", ""), 0))
    on.session.commit()
    return to_day(on.plan.id, day.id)


@router.post("/days/{day_id}/delete")
def delete_day(on: OnPlan, day: OwnedDay) -> Response:
    """Remove a day from the plan; its route, alternatives and notes go to the archive."""
    lock_day(on.session, day)
    archive_whole_day(on.session, day, Archiving(DELETED, on.viewer.username))
    on.session.delete(day)
    on.session.commit()
    flash(on.request, f"{day.name} verwijderd.", "success")
    return to_plan(on.plan.id, "#days")


@router.post("/waypoints")
def new_waypoint(on: OnPlan, form: FormFields) -> Response:
    """Add a waypoint at the place clicked on the map, on the plan page or the page of a day."""
    result = parse_waypoint_form(form, is_new=True)
    day = return_day(on, form)
    if result.errors:
        return show_waypoint_errors(on, result.errors, form, day)
    add_waypoint(on.session, on.plan.id, result.values, on.viewer.username)
    on.session.commit()
    from_map = form.get("back") == "map"  # added in the form on the map: back to the map
    if day is None and not from_map:
        return to_plan(on.plan.id, "#waypoints")
    flash(on.request, f"Waypoint {result.values['name']} toegevoegd.", "success")
    return to_plan(on.plan.id, "") if day is None else to_day(on.plan.id, day.id)


@router.post("/waypoints/{waypoint_id}")
def change_waypoint(on: OnPlan, waypoint: WaypointOfPlan, form: FormFields) -> Response:
    """Change the kind, name or note of a waypoint."""
    result = parse_waypoint_form(form, is_new=False)
    if result.errors:
        flash(on.request, " ".join(result.errors.values()), "error")
        return to_plan(on.plan.id, "#waypoints")
    waypoint.category, waypoint.name = result.values["category"], result.values["name"]
    waypoint.note = result.values["note"]
    on.session.commit()
    return to_plan(on.plan.id, "#waypoints")


@router.post("/waypoints/{waypoint_id}/delete")
def delete_waypoint(on: OnPlan, waypoint: WaypointOfPlan) -> Response:
    """Remove a waypoint."""
    on.session.delete(waypoint)
    on.session.commit()
    return to_plan(on.plan.id, "#waypoints")
