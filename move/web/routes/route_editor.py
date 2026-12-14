"""The concept of the route editor: undo and do again, save, throw away, and put back a saved
version as a new step. On the page of a day, the last save can be undone.

The router is mounted twice (app.py): for the day's own route and for its alternatives. Only
the owner of the route and of the plan may do this; every action comes back to the page it
came from.
The editor's page sends its steps without leaving the page (Accept: application/json): it
gets JSON back, {"error": null} or the reason in Dutch, and fetches what changed itself.
"""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response

from move.planning.route_draft import (
    add_step,
    discard_concept,
    redo_step,
    undo_step,
    version_route,
)
from move.planning.route_saving import save_concept, saved_version, undo_last_save
from move.planning.route_subject import RouteSubject
from move.web.auth import flash, verify_csrf
from move.web.dependencies import FormFields
from move.web.plan_access import OnPlan
from move.web.route_subjects import DAY_PREFIX, EditableRoute, editor_url
from move.web.routes.plan_items import HTTP_BAD_REQUEST, HTTP_SEE_OTHER, to_day
from move.web.templating import local_time
from move.web.viewer import current_viewer

JSON_TYPE = "application/json"
HTTP_OK = 200
router = APIRouter(dependencies=[Depends(current_viewer), Depends(verify_csrf)])
day_router = APIRouter(prefix=DAY_PREFIX, dependencies=router.dependencies)


def to_editor(subject: RouteSubject) -> RedirectResponse:
    """Back to the route editor of the day's route or the alternative."""
    return RedirectResponse(editor_url(subject), status_code=HTTP_SEE_OTHER)


def wants_json(request: Request) -> bool:
    """Whether the editor's page sent this, to stay where it is."""
    return JSON_TYPE in request.headers.get("accept", "")


def editor_answer(on: OnPlan, subject: RouteSubject, error: str | None = None) -> Response:
    """The answer to a step: JSON for the page itself, else back to the editor (with the
    reason as a message if the step was refused)."""
    if wants_json(on.request):
        return JSONResponse({"error": error}, status_code=HTTP_BAD_REQUEST if error else HTTP_OK)
    if error:
        flash(on.request, error, "error")
    return to_editor(subject)


@router.post("/editor/undo")
def undo(on: OnPlan, subject: EditableRoute) -> Response:
    """The newest step of the concept is undone."""
    if undo_step(on.session, subject):
        on.session.commit()
    return editor_answer(on, subject)


@router.post("/editor/redo")
def redo(on: OnPlan, subject: EditableRoute) -> Response:
    """The step undone last is done again."""
    if redo_step(on.session, subject):
        on.session.commit()
    return editor_answer(on, subject)


@router.post("/editor/save")
def save(on: OnPlan, subject: EditableRoute) -> Response:
    """The concept becomes the route; back to the page of the day."""
    if not save_concept(on.session, subject):
        flash(on.request, "Er zijn geen wijzigingen om op te slaan.", "error")
        return to_editor(subject)
    on.session.commit()
    if subject.alternative is None:
        flash(on.request, "De route is opgeslagen.", "success")
        return to_day(on.plan.id, subject.day.id)
    saved = "Het alternatief is opgeslagen; de route van de dag blijft zoals hij is."
    flash(on.request, saved, "success", place="alternatives")
    return to_day(on.plan.id, subject.day.id, "#alternatives")


@router.post("/editor/discard")
def discard(on: OnPlan, subject: EditableRoute) -> Response:
    """Throw the concept away; the route stays as it was."""
    if discard_concept(on.session, subject):
        on.session.commit()
        flash(on.request, "De wijzigingen zijn weggegooid.", "success")
    return to_day(on.plan.id, subject.day.id)


@router.post("/editor/restore")
def restore(on: OnPlan, subject: EditableRoute, form: FormFields) -> Response:
    """A saved version becomes the newest step of the concept."""
    version_id = form.get("version", "")
    version = (
        saved_version(on.session, subject, int(version_id)) if version_id.isdecimal() else None
    )
    if version is None:
        return editor_answer(on, subject, "Deze versie bestaat niet meer.")
    label = f"Versie van {local_time(version.created_at)} teruggezet"
    add_step(on.session, subject, version_route(version), label)
    on.session.commit()
    return editor_answer(on, subject)


@day_router.post("/route/undo")
def undo_save(on: OnPlan, subject: EditableRoute) -> Response:
    """On the page of a day: put back the route from before the last save."""
    if undo_last_save(on.session, subject.day):
        on.session.commit()
        flash(on.request, "De vorige versie van de route is teruggezet.", "success")
    else:
        flash(on.request, "Er is geen vorige versie om terug te zetten.", "error")
    return to_day(on.plan.id, subject.day.id)
