"""The tools of the route editor: each change becomes a new step of the concept (route_draft.py)
with a label for the list of steps. Verleggen and Stuk eruit replace a stretch, Verlengen adds
to an end, Overnemen takes a stretch of an inspiration route, Inkorten cuts an end off,
Omdraaien turns the route around.

New lines are asked from BRouter again, as the preview was: nothing the page sends but the
places is stored. A refusal comes back as a message on the editor.
"""

from collections.abc import Callable

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy.orm import Session

from move.planning.day_edits import DayEditError
from move.planning.reroute import plan_reroute, rerouted, summarize, turned_around
from move.planning.route_draft import WorkingRoute, add_step, concept_of, working_route
from move.planning.route_extend import START, extended, plan_extension, summarize_extension
from move.planning.route_subject import RouteSubject
from move.planning.route_trim import removed_m, trim_place, trimmed
from move.planning.take_over import plan_take_over, summarize_take_over
from move.web.auth import verify_csrf
from move.web.dependencies import FormFields
from move.web.formatting import km_text
from move.web.plan_access import OnPlan
from move.web.plan_reroute_forms import (
    brouter_fetch,
    parse_extension,
    parse_reroute,
    parse_side_place,
)
from move.web.route_editor_page import signed_km
from move.web.route_subjects import EditableRoute
from move.web.routes.route_editor import editor_answer
from move.web.taken_inspiration import taken_source
from move.web.viewer import current_viewer

router = APIRouter(prefix="/editor", dependencies=[Depends(current_viewer), Depends(verify_csrf)])
SIDE_NAMES = {START: "het begin", "end": "het eind"}
DRAW_TOOL = "draw"  # Tekenen: a new leg at the end, place by place
Change = tuple[WorkingRoute, str]  # the new route and the label of the step
Edit = Callable[[Session, RouteSubject, WorkingRoute, FormFields], Change]


def edit_route(on: OnPlan, subject: RouteSubject, form: FormFields, edit: Edit) -> Response:
    """Make the change on the route being edited and keep it as a step; back to the editor."""
    try:
        working = working_route(on.session, subject, concept_of(on.session, subject))
        change, label = edit(on.session, subject, working, form)
    except DayEditError as error:  # nothing was written yet
        return editor_answer(on, subject, str(error))
    add_step(on.session, subject, change, label)
    on.session.commit()
    return editor_answer(on, subject)


def reroute_edit(
    session: Session, subject: RouteSubject, working: WorkingRoute, form: FormFields
) -> Change:
    """Verleggen through the places, or without places Stuk eruit."""
    wanted = parse_reroute(form)
    if wanted is None:
        raise DayEditError("Kies het begin en het eind van het stuk op de route.")
    with brouter_fetch() as fetch:
        reroute = plan_reroute(session, working.route, wanted, fetch)
    summary = summarize(session, working, subject.has_elevation, reroute)
    lengths = f"{km_text(summary.old_m)} → {km_text(summary.new_m)}"
    label = f"Verlegd: {lengths}" if wanted.via else f"Stuk eruit: {lengths}"
    return rerouted(session, working, subject.has_elevation, reroute), label


def extend_edit(
    session: Session, subject: RouteSubject, working: WorkingRoute, form: FormFields
) -> Change:
    """Verlengen at the start or the end, to the place it was dragged to; or Tekenen."""
    wanted = parse_extension(form)
    if wanted is None:
        raise DayEditError("Sleep het begin of het eind van de route naar een nieuwe plek.")
    with brouter_fetch() as fetch:
        extension = plan_extension(session, working.route, wanted, fetch)
    added_m = summarize_extension(session, extension, subject.has_elevation).added_m
    label = f"Verlengd bij {SIDE_NAMES[extension.side]}: {signed_km(added_m)}"
    if form.get("tool") == DRAW_TOOL:
        label = f"Getekend: {signed_km(added_m)}"
    return extended(session, working, subject.has_elevation, extension), label


def take_over_edit(
    session: Session, subject: RouteSubject, working: WorkingRoute, form: FormFields
) -> Change:
    """Overnemen: a stretch of an inspiration route of the plan, connected to the route."""
    source, wanted = taken_source(session, subject.day.plan_id, form)
    with brouter_fetch() as fetch:
        take = plan_take_over(session, working.route, source.parts, wanted, fetch)
    summary = summarize_take_over(session, working, subject.has_elevation, take)
    label = f"Overgenomen: {km_text(summary.taken_m)} uit {source.name}"
    return rerouted(session, working, subject.has_elevation, take.reroute), label


def trim_edit(
    session: Session, subject: RouteSubject, working: WorkingRoute, form: FormFields
) -> Change:
    """Inkorten: the start (or the end) up to the place goes."""
    wanted = parse_side_place(form)
    if wanted is None:
        raise DayEditError("Kies een plek op de route en welk deel eraf moet.")
    side, place = wanted
    cut = trim_place(session, working.route, place)
    label = f"Ingekort bij {SIDE_NAMES[side]}: {signed_km(-removed_m(cut, side))}"
    return trimmed(session, working, cut, side), label


def reverse_edit(
    session: Session, _subject: RouteSubject, working: WorkingRoute, _form: FormFields
):
    """Omdraaien: the end becomes the start."""
    return turned_around(session, working), "Omgedraaid"


@router.post("/reroute")
def reroute(on: OnPlan, subject: EditableRoute, form: FormFields) -> Response:
    """Replace a stretch by BRouter's route through places, or take it out."""
    return edit_route(on, subject, form, reroute_edit)


@router.post("/extend")
def extend(on: OnPlan, subject: EditableRoute, form: FormFields) -> Response:
    """Make the route longer at its start or end."""
    return edit_route(on, subject, form, extend_edit)


@router.post("/takeover")
def take_over(on: OnPlan, subject: EditableRoute, form: FormFields) -> Response:
    """Take a stretch of an inspiration route into the route."""
    return edit_route(on, subject, form, take_over_edit)


@router.post("/trim")
def trim(on: OnPlan, subject: EditableRoute, form: FormFields) -> Response:
    """Cut off the start or the end of the route."""
    return edit_route(on, subject, form, trim_edit)


@router.post("/reverse")
def reverse(on: OnPlan, subject: EditableRoute, form: FormFields) -> Response:
    """Turn the route around."""
    return edit_route(on, subject, form, reverse_edit)
