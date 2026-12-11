"""Planning screens: the overview of all plans (start a new one there) and one plan, with
renaming, sharing, notes and deleting.

Everyone who may see a plan may change it; only its owner chooses who sees it and may
delete it. Days and waypoints are handled in plan_items.py.
"""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from move.db.queries.plans import NotesEdit, create_plan, save_notes, set_sharing
from move.db.queries.users import user_choices
from move.planning.import_gpx import import_files
from move.web.auth import flash, verify_csrf
from move.web.dependencies import DatabaseSession, FormFields
from move.web.plan_access import OnPlan, OwnedPlan, VisiblePlan
from move.web.plan_forms import (
    MAX_PLAN_NAME_LENGTH,
    parse_name,
    parse_notes_form,
    parse_point,
    parse_sharing,
)
from move.web.plan_page import render_plan
from move.web.plan_uploads import flash_import_result, uploaded_files
from move.web.plans_overview import render_overview
from move.web.viewer import CurrentViewer, current_viewer

HTTP_SEE_OTHER = 303
HTTP_BAD_REQUEST = 400
HTTP_CONFLICT = 409

router = APIRouter(prefix="/plans", dependencies=[Depends(current_viewer)])
form_router = APIRouter(
    prefix="/plans", dependencies=[Depends(current_viewer), Depends(verify_csrf)]
)


def to_plan(plan_id: int, anchor: str = "") -> RedirectResponse:
    """Back to the plan after a form, so a reload does not submit it again."""
    return RedirectResponse(f"/plans/{plan_id}{anchor}", status_code=HTTP_SEE_OTHER)


@router.get("", response_class=HTMLResponse)
def plans_page(request: Request, session: DatabaseSession, viewer: CurrentViewer) -> Response:
    """All plans on a map and in a list, and the form to start a new one."""
    return render_overview(request, session, viewer, {})


@router.get("/{plan_id}", response_class=HTMLResponse)
def plan_page(
    request: Request, session: DatabaseSession, viewer: CurrentViewer, plan: VisiblePlan
) -> HTMLResponse:
    """One plan: map, days, waypoints, notes and (for the owner) sharing.

    ?lat=..&lon=.. (from 'Waypoint hier' on the page of a day) chooses the new waypoint's place.
    """
    point = parse_point(dict(request.query_params))
    extra = {"waypoint_form": {"lat": point[0], "lon": point[1]}} if point else {}
    return render_plan(request, session, viewer, plan, extra)


@form_router.post("")
async def new_plan(request: Request, session: DatabaseSession, viewer: CurrentViewer) -> Response:
    """Start a plan owned by the viewer, with the GPX files chosen right away."""
    form = await request.form()
    result = parse_name({"name": str(form.get("name", ""))}, MAX_PLAN_NAME_LENGTH)
    if result.errors:
        extra = {"errors": result.errors, "name": result.values["name"]}
        return render_overview(request, session, viewer, extra | {"status_code": HTTP_BAD_REQUEST})
    plan = create_plan(session, result.values["name"], viewer.user_id)
    imported = import_files(session, plan.id, await uploaded_files(form), viewer.username)
    session.commit()
    flash_import_result(request, imported, f"Planning {plan.name} gemaakt.")
    return to_plan(plan.id)


@form_router.post("/{plan_id}/name")
def rename_plan(on: OnPlan, form: FormFields) -> Response:
    """Give the plan another name."""
    result = parse_name(form, MAX_PLAN_NAME_LENGTH)
    if result.errors:
        flash(on.request, result.errors["name"], "error")
        return to_plan(on.plan.id)
    on.plan.name = result.values["name"]
    on.session.commit()
    return to_plan(on.plan.id)


@form_router.post("/{plan_id}/sharing")
def share_plan(
    request: Request, session: DatabaseSession, plan: OwnedPlan, form: FormFields
) -> Response:
    """Choose who else sees the plan (owner only)."""
    user_ids = {user_id for user_id, _ in user_choices(session)}
    members, with_admin = parse_sharing(form, user_ids)
    set_sharing(session, plan, members, with_admin)
    session.commit()
    flash(request, "Opgeslagen wie deze planning ziet.", "success")
    return to_plan(plan.id, "#sharing")


@form_router.post("/{plan_id}/delete")
def delete_plan(request: Request, session: DatabaseSession, plan: OwnedPlan) -> Response:
    """Delete the plan with its days, waypoints and notes (owner only)."""
    name = plan.name
    session.delete(plan)
    session.commit()
    flash(request, f"Planning {name} verwijderd.", "success")
    return RedirectResponse("/plans", status_code=HTTP_SEE_OTHER)


@form_router.post("/{plan_id}/notes")
def save_plan_notes(on: OnPlan, form: FormFields) -> Response:
    """Store the notes, unless someone else saved them since this page was opened."""
    result = parse_notes_form(form)
    status = HTTP_BAD_REQUEST
    if not result.errors:
        edit = NotesEdit(**result.values, author=on.viewer.username, saved_at=datetime.now(UTC))
        if save_notes(on.session, on.plan, edit):
            on.session.commit()
            flash(on.request, "Notities opgeslagen.", "success")
            return to_plan(on.plan.id, "#notes")
        status = HTTP_CONFLICT
    extra = {"errors": result.errors, "notes_draft": result.values["text"], "status_code": status}
    if result.errors:  # keep the version that was read, so a later save still sees a conflict
        extra["notes_version"] = result.values["read_version"]
    return render_plan(on.request, on.session, on.viewer, on.plan, extra)
