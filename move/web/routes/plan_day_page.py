"""The page of one day of a plan: its route alone on the map, where the day is edited."""

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse

from move.web.plan_access import DayOfPlan, OnPlan
from move.web.plan_day_page import render_day
from move.web.route_editor_page import render_editor
from move.web.viewer import current_viewer

router = APIRouter(prefix="/plans/{plan_id}", dependencies=[Depends(current_viewer)])


@router.get("/days/{day_id}", response_class=HTMLResponse)
def day_page(on: OnPlan, day: DayOfPlan) -> HTMLResponse:
    """One day of a plan: map, profile, workouts and the forms that change it."""
    return render_day(on, day)


@router.get("/days/{day_id}/editor", response_class=HTMLResponse)
def editor_page(on: OnPlan, day: DayOfPlan) -> HTMLResponse:
    """The route editor of a day: change the route step by step, then save or throw away."""
    return render_editor(on, day)


@router.get("/days/{day_id}/editor/panel", response_class=HTMLResponse)
def editor_panel(on: OnPlan, day: DayOfPlan) -> HTMLResponse:
    """The sidebar of the route editor alone, to show anew after a step."""
    return render_editor(on, day, "_plan_day_editor_panel.html")
