"""The concept of the route editor: undo and do again, save, throw away, and put back a saved
version as a new step. On the page of a day, the last save can be undone.

Everyone who may see the plan may do this; every action comes back to the page it came from.
"""

from fastapi import APIRouter, Depends
from fastapi.responses import RedirectResponse, Response

from move.planning.route_draft import (
    add_step,
    discard_concept,
    redo_step,
    undo_step,
    version_route,
)
from move.planning.route_saving import save_concept, saved_version, undo_last_save
from move.web.auth import flash, verify_csrf
from move.web.dependencies import FormFields
from move.web.plan_access import DayOfPlan, OnPlan
from move.web.routes.plan_items import HTTP_SEE_OTHER, to_day
from move.web.templating import local_time
from move.web.viewer import current_viewer

router = APIRouter(
    prefix="/plans/{plan_id}/days/{day_id}",
    dependencies=[Depends(current_viewer), Depends(verify_csrf)],
)


def to_editor(plan_id: int, day_id: int) -> RedirectResponse:
    """Back to the route editor of the day."""
    return RedirectResponse(f"/plans/{plan_id}/days/{day_id}/editor", status_code=HTTP_SEE_OTHER)


@router.post("/editor/undo")
def undo(on: OnPlan, day: DayOfPlan) -> Response:
    """The newest step of the concept is undone."""
    if undo_step(on.session, day):
        on.session.commit()
    return to_editor(on.plan.id, day.id)


@router.post("/editor/redo")
def redo(on: OnPlan, day: DayOfPlan) -> Response:
    """The step undone last is done again."""
    if redo_step(on.session, day):
        on.session.commit()
    return to_editor(on.plan.id, day.id)


@router.post("/editor/save")
def save(on: OnPlan, day: DayOfPlan) -> Response:
    """The concept becomes the day's route; back to the page of the day."""
    if not save_concept(on.session, day):
        flash(on.request, "Er zijn geen wijzigingen om op te slaan.", "error")
        return to_editor(on.plan.id, day.id)
    on.session.commit()
    flash(on.request, "De route is opgeslagen.", "success")
    return to_day(on.plan.id, day.id)


@router.post("/editor/discard")
def discard(on: OnPlan, day: DayOfPlan) -> Response:
    """Throw the concept away; the day keeps its route."""
    if discard_concept(on.session, day):
        on.session.commit()
        flash(on.request, "De wijzigingen zijn weggegooid.", "success")
    return to_day(on.plan.id, day.id)


@router.post("/editor/restore")
def restore(on: OnPlan, day: DayOfPlan, form: FormFields) -> Response:
    """A saved version becomes the newest step of the concept."""
    version_id = form.get("version", "")
    version = saved_version(on.session, day, int(version_id)) if version_id.isdecimal() else None
    if version is None:
        flash(on.request, "Deze versie bestaat niet meer.", "error")
        return to_editor(on.plan.id, day.id)
    label = f"Versie van {local_time(version.created_at)} teruggezet"
    add_step(on.session, day, version_route(version), label)
    on.session.commit()
    return to_editor(on.plan.id, day.id)


@router.post("/route/undo")
def undo_save(on: OnPlan, day: DayOfPlan) -> Response:
    """On the page of a day: put back the route from before the last save."""
    if undo_last_save(on.session, day):
        on.session.commit()
        flash(on.request, "De vorige versie van de route is teruggezet.", "success")
    else:
        flash(on.request, "Er is geen vorige versie om terug te zetten.", "error")
    return to_day(on.plan.id, day.id)
