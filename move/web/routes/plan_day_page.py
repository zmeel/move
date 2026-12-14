"""The page of one day of a plan: its route alone on the map, where the day is edited; and the
route editor of the day's route or of an alternative (editor_router, mounted twice in app.py).
"""

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse

from move.web.plan_access import DayOfPlan, OnPlan
from move.web.plan_day_page import render_day
from move.web.route_editor_page import render_editor
from move.web.route_subjects import EditableRoute
from move.web.viewer import current_viewer

router = APIRouter(prefix="/plans/{plan_id}", dependencies=[Depends(current_viewer)])
editor_router = APIRouter(dependencies=[Depends(current_viewer)])


@router.get("/days/{day_id}", response_class=HTMLResponse)
def day_page(on: OnPlan, day: DayOfPlan) -> HTMLResponse:
    """One day of a plan: map, profile, workouts and the forms that change it."""
    return render_day(on, day)


@editor_router.get("/editor", response_class=HTMLResponse)
def editor_page(on: OnPlan, subject: EditableRoute) -> HTMLResponse:
    """The route editor: change the route step by step, then save or throw away."""
    return render_editor(on, subject)


@editor_router.get("/editor/panel", response_class=HTMLResponse)
def editor_panel(on: OnPlan, subject: EditableRoute) -> HTMLResponse:
    """The sidebar of the route editor alone, to show anew after a step."""
    return render_editor(on, subject, "_plan_day_editor_panel.html")
