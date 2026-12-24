"""Draw a new day on the map (Nieuwe dag tekenen): tap a start and an end, and BRouter lays
the road between them (drawn_day.py). Two taps on an inspiration route can also make that
stretch of it the new day (taken_day.py). The day opens in the route editor, to go on with.
"""

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from move.config import get_settings
from move.db.models import PlanDay
from move.planning.day_edits import DayEditError
from move.planning.drawn_day import draw_day
from move.planning.taken_day import take_day
from move.routing.profiles import profile_choices
from move.web.auth import flash, verify_csrf
from move.web.dependencies import FormFields
from move.web.plan_access import OnPlan
from move.web.plan_reroute_forms import brouter_fetch, parse_place, parse_style
from move.web.routes.plan_items import HTTP_SEE_OTHER
from move.web.taken_inspiration import taken_source
from move.web.templating import templates
from move.web.viewer import current_viewer

router = APIRouter(prefix="/plans/{plan_id}/draw", dependencies=[Depends(current_viewer)])


def to_draw_page(plan_id: int) -> RedirectResponse:
    """Back to the page to draw a day on."""
    return RedirectResponse(f"/plans/{plan_id}/draw", status_code=HTTP_SEE_OTHER)


@router.get("", response_class=HTMLResponse)
def draw_page(on: OnPlan) -> HTMLResponse:
    """A map with the plan's days, to tap the start and end of a new day on."""
    profiles = profile_choices(get_settings().brouter_profile)
    context = {"plan": on.plan, "profiles": profiles}
    return templates.TemplateResponse(on.request, "plan_day_draw.html", context)


def drawn(on: OnPlan, form: FormFields) -> PlanDay:
    """The day from the start to the end along the roads BRouter finds."""
    start, end = parse_place(form.get("start", "")), parse_place(form.get("end", ""))
    style = parse_style(form)
    if start is None or end is None or style is None:
        raise DayEditError("Tik op de kaart op het begin en het eind van de dag.")
    with brouter_fetch() as fetch:
        return draw_day(on.session, on.plan.id, (start, end), style, fetch)


def taken(on: OnPlan, form: FormFields) -> PlanDay:
    """The day that is a stretch of an inspiration route the plan shows."""
    source, wanted = taken_source(on.session, on.plan.id, form)
    with brouter_fetch() as fetch:
        return take_day(on.session, on.plan.id, source, wanted, fetch)


@router.post("", dependencies=[Depends(verify_csrf)])
def draw(on: OnPlan, form: FormFields) -> Response:
    """Add the day as the last one of the plan, and open it in the route editor."""
    is_taken = bool(form.get("inspiration_id"))
    try:
        day = taken(on, form) if is_taken else drawn(on, form)
        day.route_owner_id = on.viewer.user_id  # who draws a day owns its route
    except DayEditError as error:  # nothing was written yet
        flash(on.request, str(error), "error")
        return to_draw_page(on.plan.id)
    on.session.commit()
    editor = f"/plans/{on.plan.id}/days/{day.id}/editor" + ("" if is_taken else "?tool=draw")
    return RedirectResponse(editor, status_code=HTTP_SEE_OTHER)
