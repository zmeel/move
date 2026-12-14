"""The support points (steunpunten) and legs in the route editor: move a support point, take
one out or add one, and lay a leg again with another profile or straight (route_anchors.py).
Each change is a step of the concept, as the other tools (route_editor_edits.py).
"""

from collections.abc import Mapping

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy.orm import Session

from move.planning.day_edits import DayEditError
from move.planning.reroute import rerouted
from move.planning.route_anchors import moved_anchor, relaid_leg, removed_anchor, with_anchor
from move.planning.route_draft import WorkingRoute
from move.planning.route_subject import RouteSubject
from move.routing.profiles import PROFILE_NAMES
from move.web.auth import verify_csrf
from move.web.dependencies import FormFields
from move.web.plan_access import OnPlan
from move.web.plan_reroute_forms import brouter_fetch, parse_place, parse_style
from move.web.route_subjects import EditableRoute
from move.web.routes.route_editor_edits import Change, edit_route
from move.web.viewer import current_viewer

router = APIRouter(prefix="/editor", dependencies=[Depends(current_viewer), Depends(verify_csrf)])
MAX_INDEX_DIGITS = 4


def parse_index(fields: Mapping[str, str], name: str) -> int:
    """The number of a support point or leg; refused if it is not one."""
    raw = fields.get(name, "")
    if not raw.isdecimal() or len(raw) > MAX_INDEX_DIGITS:
        raise DayEditError("Kies een steunpunt of een stuk van de route.")
    return int(raw)


def required_place(fields: Mapping[str, str]) -> tuple[float, float]:
    """The place on the map the change is about."""
    place = parse_place(fields.get("place", ""))
    if place is None:
        raise DayEditError("Kies een plek op de kaart.")
    return place


def move_edit(
    session: Session, subject: RouteSubject, working: WorkingRoute, form: FormFields
) -> Change:
    """Move a support point; the legs next to it are laid again."""
    index = parse_index(form, "anchor")
    with brouter_fetch() as fetch:
        reroute = moved_anchor(session, working, (index, required_place(form)), fetch)
    return rerouted(
        session, working, subject.has_elevation, reroute
    ), f"Steunpunt {index + 1} verplaatst"


def remove_edit(session: Session, subject: RouteSubject, working: WorkingRoute, form: FormFields):
    """Take a support point out; its two legs become one."""
    index = parse_index(form, "anchor")
    with brouter_fetch() as fetch:
        reroute = removed_anchor(session, working, index, fetch)
    changed = rerouted(session, working, subject.has_elevation, reroute)
    return changed, f"Steunpunt {index + 1} weggehaald"


def add_edit(
    session: Session, _subject: RouteSubject, working: WorkingRoute, form: FormFields
) -> Change:
    """Add a support point on a leg that is not fixed."""
    return with_anchor(session, working, required_place(form)), "Steunpunt toegevoegd"


def leg_edit(
    session: Session, subject: RouteSubject, working: WorkingRoute, form: FormFields
) -> Change:
    """Lay a leg again: straight, or by BRouter with the profile chosen."""
    index, style = parse_index(form, "leg"), parse_style(form)
    if style is None:
        raise DayEditError("Kies een profiel uit de lijst.")
    with brouter_fetch() as fetch:
        reroute = relaid_leg(session, working, (index, style), fetch)
    how = "recht" if style.straight else PROFILE_NAMES.get(style.profile, style.profile)
    return rerouted(session, working, subject.has_elevation, reroute), f"Stuk {index + 1}: {how}"


@router.post("/anchor")
def move_anchor(on: OnPlan, subject: EditableRoute, form: FormFields) -> Response:
    """Move a support point to a new place."""
    return edit_route(on, subject, form, move_edit)


@router.post("/anchor/remove")
def remove_anchor(on: OnPlan, subject: EditableRoute, form: FormFields) -> Response:
    """Take a support point out."""
    return edit_route(on, subject, form, remove_edit)


@router.post("/anchor/add")
def add_anchor(on: OnPlan, subject: EditableRoute, form: FormFields) -> Response:
    """Add a support point on the route."""
    return edit_route(on, subject, form, add_edit)


@router.post("/leg")
def relay_leg(on: OnPlan, subject: EditableRoute, form: FormFields) -> Response:
    """Lay a leg again, with another profile or straight."""
    return edit_route(on, subject, form, leg_edit)
