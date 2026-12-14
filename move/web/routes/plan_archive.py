"""The archive of a plan: the page, an archived route as a GPX file, bringing one back as an
alternative of a day or as a new day, renaming it and deleting it for good.

Everyone who may see the plan may look and bring routes back (as their own). Renaming and
deleting for good are for whose route it was, or the plan's owner.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from move.db.models import PlanArchivedRoute
from move.db.queries.plan_archive import archived_points, archived_route
from move.planning.archive_restore import restore_as_alternative, restore_as_day
from move.planning.gpx import GpxTrack
from move.planning.gpx_export import gpx_document
from move.web.auth import flash, verify_csrf
from move.web.dependencies import DatabaseSession, FormFields
from move.web.plan_access import HTTP_FORBIDDEN, HTTP_NOT_FOUND, OnPlan, VisiblePlan
from move.web.plan_archive_page import render_archive
from move.web.plan_forms import MAX_DAY_NAME_LENGTH, parse_name
from move.web.route_subjects import may_change_route
from move.web.routes.plan_gpx import gpx_download
from move.web.routes.plan_items import HTTP_SEE_OTHER, return_day, to_day
from move.web.viewer import current_viewer

router = APIRouter(prefix="/plans/{plan_id}/archive", dependencies=[Depends(current_viewer)])
form_router = APIRouter(
    prefix="/plans/{plan_id}/archive/{archived_id}",
    dependencies=[Depends(current_viewer), Depends(verify_csrf)],
)
FromDay = Annotated[int | None, Query(alias="day")]  # the day whose page linked here
NOT_YOURS = "Alleen wie de route had, of de maker van de tocht, mag dit."


def archived_of(session: DatabaseSession, plan: VisiblePlan, archived_id: int) -> PlanArchivedRoute:
    """Dependency: an archived route of the plan in the URL, else 404."""
    archived = archived_route(session, plan.id, archived_id)
    if archived is None:
        raise HTTPException(HTTP_NOT_FOUND, "Deze route staat niet (meer) in het archief.")
    return archived


Archived = Annotated[PlanArchivedRoute, Depends(archived_of)]


def owned_archived(on: OnPlan, archived: Archived) -> PlanArchivedRoute:
    """Dependency: the archived route, if it was the viewer's or the viewer made the plan."""
    if not may_change_route(on, archived.owner_user_id):
        raise HTTPException(HTTP_FORBIDDEN, NOT_YOURS)
    return archived


OwnedArchived = Annotated[PlanArchivedRoute, Depends(owned_archived)]


def to_archive(plan_id: int, form: dict[str, str]) -> RedirectResponse:
    """Back to the archive page, still with the way back to the day it was opened from."""
    from_day = form.get("from_day", "")
    query = f"?day={from_day}" if from_day.isdecimal() else ""
    return RedirectResponse(f"/plans/{plan_id}/archive{query}", status_code=HTTP_SEE_OTHER)


@router.get("", response_class=HTMLResponse)
def archive_page(on: OnPlan, day_id: FromDay = None) -> HTMLResponse:
    """Every archived route of the plan on a map and in a list; from the page of a day (?day=),
    with a way back to that day."""
    return render_archive(on, day_id)


@router.get("/{archived_id}/gpx")
def archived_gpx(on: OnPlan, archived: Archived) -> Response:
    """An archived route as a GPX file."""
    name = f"{on.plan.name} - {archived.name}"
    track = GpxTrack(archived.name, archived_points(on.session, archived))
    return gpx_download(gpx_document(name, [track], []), name)


@form_router.post("/alternative")
def as_alternative(on: OnPlan, archived: Archived, form: FormFields) -> Response:
    """Bring the route back as your own alternative of the day chosen; on to its editor."""
    day = return_day(on, form)
    if day is None:
        flash(on.request, "Kies de dag waar de route een alternatief van wordt.", "error")
        return to_archive(on.plan.id, form)
    alternative = restore_as_alternative(on.session, archived, day, on.viewer.user_id)
    on.session.commit()
    flash(on.request, f"{alternative.name} is nu een alternatief van {day.name}.", "success")
    return to_day(on.plan.id, day.id, "#alternatives")


@form_router.post("/day")
def as_day(on: OnPlan, archived: Archived) -> Response:
    """Bring the route back as a new last day of the plan, with its notes."""
    day = restore_as_day(on.session, archived, on.viewer.user_id)
    on.session.commit()
    flash(on.request, f"{day.name} is weer een dag van de tocht, achteraan.", "success")
    return to_day(on.plan.id, day.id)


@form_router.post("/name")
def rename(on: OnPlan, archived: OwnedArchived, form: FormFields) -> Response:
    """Give an archived route another name."""
    result = parse_name(form, MAX_DAY_NAME_LENGTH)
    if result.errors:
        flash(on.request, result.errors["name"], "error")
    else:
        archived.name = result.values["name"]
        on.session.commit()
    return to_archive(on.plan.id, form)


@form_router.post("/delete")
def delete_for_good(on: OnPlan, archived: OwnedArchived, form: FormFields) -> Response:
    """Delete an archived route for good."""
    name = archived.name
    on.session.delete(archived)
    on.session.commit()
    flash(on.request, f"{name} is definitief verwijderd.", "success")
    return to_archive(on.plan.id, form)
