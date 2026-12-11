"""The page of one day of a plan: its route alone on the map, where the day is edited."""

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse

from move.web.plan_access import DayOfPlan, OnPlan
from move.web.plan_day_page import render_day
from move.web.viewer import current_viewer

router = APIRouter(prefix="/plans/{plan_id}", dependencies=[Depends(current_viewer)])


@router.get("/days/{day_id}", response_class=HTMLResponse)
def day_page(on: OnPlan, day: DayOfPlan) -> HTMLResponse:
    """One day of a plan: map, profile, workouts and the forms that change it."""
    return render_day(on.request, on.session, on.viewer, on.plan, day)
