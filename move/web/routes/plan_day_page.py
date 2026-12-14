"""The page of one day of a plan: its route alone on the map, where the day is edited; and the
route editor of the day's route or of an alternative (editor_router, mounted twice in app.py).

The editor of a route you may not change, or of an alternative that is gone (an old link, the
back button), goes to the page of the day with a message that says why and what to do.
"""

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse, Response

from move.web.auth import flash
from move.web.plan_access import DayOfPlan, OnPlan
from move.web.plan_day_page import render_day
from move.web.plan_day_routes import owner_name
from move.web.route_editor_page import render_editor
from move.web.route_subjects import EditableRoute, MaybeRouteOfDay, may_change_route
from move.web.routes.plan_items import to_day
from move.web.viewer import current_viewer

router = APIRouter(prefix="/plans/{plan_id}", dependencies=[Depends(current_viewer)])
editor_router = APIRouter(dependencies=[Depends(current_viewer)])


@router.get("/days/{day_id}", response_class=HTMLResponse)
def day_page(on: OnPlan, day: DayOfPlan) -> HTMLResponse:
    """One day of a plan: map, profile, workouts and the forms that change it."""
    return render_day(on, day)


def gone_alternative(on: OnPlan, day: DayOfPlan) -> Response:
    """An alternative that is no longer there: it is in the archive, or was chosen."""
    archive = (f"/plans/{on.plan.id}/archive?day={day.id}", "Naar het 🗄 Archief →")
    message = "Dit alternatief is er niet meer: het is weggehaald of gekozen als route van de dag."
    flash(on.request, message, "error", archive, "alternatives")
    return to_day(on.plan.id, day.id, "#alternatives")


def not_yours(on: OnPlan, day: DayOfPlan, owner_id: int | None, is_alternative: bool) -> Response:
    """A route someone else owns: say whose it is and that a copy is yours to edit."""
    whose, it = ("Dit alternatief", "het") if is_alternative else ("Deze route", "hem")
    name = owner_name(on.session, owner_id)
    flash(on.request, f"{whose} is van {name}. Maak een kopie om {it} te bewerken.", "error")
    return to_day(on.plan.id, day.id, "#alternatives" if is_alternative else "")


@editor_router.get("/editor", response_class=HTMLResponse)
def editor_page(on: OnPlan, day: DayOfPlan, subject: MaybeRouteOfDay) -> Response:
    """The route editor: change the route step by step, then save or throw away."""
    if subject is None:
        return gone_alternative(on, day)
    if not may_change_route(on, subject.owner_id):
        return not_yours(on, day, subject.owner_id, subject.alternative is not None)
    return render_editor(on, subject)


@editor_router.get("/editor/panel", response_class=HTMLResponse)
def editor_panel(on: OnPlan, subject: EditableRoute) -> HTMLResponse:
    """The sidebar of the route editor alone, to show anew after a step."""
    return render_editor(on, subject, "_plan_day_editor_panel.html")
