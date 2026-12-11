"""Notes of a plan and of each of its days: save them from the editor, tick a task in the
notes, and show a preview of Markdown. Everyone who may see the plan may do this.

A save based on an older version is refused (409) and shows both texts. Ticking a task
answers in JSON with the new text and version, so the page does not need to reload.
"""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse, JSONResponse, Response

from move.db.models import Plan, PlanDay
from move.db.queries.notes import NotesEdit, save_notes
from move.planning.note_tasks import toggle_task
from move.web.auth import flash, verify_csrf
from move.web.dependencies import FormFields
from move.web.forms import FormResult
from move.web.notes_markdown import render_notes
from move.web.plan_access import DayOfPlan, OnPlan, PlanRequest
from move.web.plan_day_page import render_day
from move.web.plan_forms import MAX_NOTES_LENGTH, parse_notes_form, parse_task_form
from move.web.plan_page import render_plan
from move.web.routes.plan_items import to_day, to_plan
from move.web.viewer import current_viewer

HTTP_BAD_REQUEST = 400
HTTP_CONFLICT = 409
NOT_A_TASK = "Dit vinkje hoort niet bij een taak in de notities. Laad de pagina opnieuw."
CHANGED_MEANWHILE = "Iemand heeft de notities intussen gewijzigd. Laad de pagina opnieuw."

router = APIRouter(dependencies=[Depends(current_viewer), Depends(verify_csrf)])


def store_notes(on: PlanRequest, record: Plan | PlanDay, edit_text: str, version: int) -> bool:
    """Save the notes for the viewer now; False when someone saved since that version."""
    edit = NotesEdit(edit_text, version, on.viewer.username, datetime.now(UTC))
    if not save_notes(on.session, record, edit):
        return False
    on.session.commit()
    return True


def refused_notes(result: FormResult) -> dict:
    """What the page shows again after a refused save: the text typed, and why (400/409)."""
    status = HTTP_BAD_REQUEST if result.errors else HTTP_CONFLICT
    extra = {"errors": result.errors, "notes_draft": result.values["text"], "status_code": status}
    if result.errors:  # keep the version that was read, so a later save still sees a conflict
        extra["notes_version"] = result.values["read_version"]
    return extra


def saved(on: PlanRequest, record: Plan | PlanDay, result: FormResult) -> bool:
    """Check and store the submitted notes; flash on success."""
    values = result.values
    if result.errors or not store_notes(on, record, values["text"], values["read_version"]):
        return False
    flash(on.request, "Notities opgeslagen.", "success")
    return True


@router.post("/plans/{plan_id}/notes")
def save_plan_notes(on: OnPlan, form: FormFields) -> Response:
    """Store the notes of the trip, unless someone else saved them since the page was opened."""
    result = parse_notes_form(form)
    if saved(on, on.plan, result):
        return to_plan(on.plan.id, "#notes")
    return render_plan(on.request, on.session, on.viewer, on.plan, refused_notes(result))


@router.post("/plans/{plan_id}/days/{day_id}/notes")
def save_day_notes(on: OnPlan, day: DayOfPlan, form: FormFields) -> Response:
    """Store the notes of one day, on the page of that day."""
    result = parse_notes_form(form)
    if saved(on, day, result):
        return to_day(on.plan.id, day.id, "#notes")
    return render_day(on, day, refused_notes(result))


def tick_task(on: PlanRequest, record: Plan | PlanDay, form: FormFields) -> JSONResponse:
    """Tick or untick one task; the new text and version, or why not (400/409)."""
    tick = parse_task_form(form)
    text = toggle_task(record.notes, tick.line_index, tick.done) if tick else None
    if tick is None or text is None:
        return JSONResponse({"error": NOT_A_TASK}, status_code=HTTP_BAD_REQUEST)
    if not store_notes(on, record, text, tick.read_version):
        return JSONResponse({"error": CHANGED_MEANWHILE}, status_code=HTTP_CONFLICT)
    return JSONResponse({"version": record.notes_version, "notes": record.notes})


@router.post("/plans/{plan_id}/notes/task")
def tick_plan_task(on: OnPlan, form: FormFields) -> JSONResponse:
    """A task in the notes of the trip, ticked in the read view."""
    return tick_task(on, on.plan, form)


@router.post("/plans/{plan_id}/days/{day_id}/notes/task")
def tick_day_task(on: OnPlan, day: DayOfPlan, form: FormFields) -> JSONResponse:
    """A task in the notes of a day, ticked in the read view."""
    return tick_task(on, day, form)


@router.post("/notes/preview")
def preview_notes(form: FormFields) -> HTMLResponse:
    """The editor's Voorbeeld tab: the notes as they will look once saved."""
    text = form.get("notes", "")[:MAX_NOTES_LENGTH]
    return HTMLResponse(render_notes(text))
