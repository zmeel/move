"""Workouts screens: the filterable list and the page of one workout."""

from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse

from move.config import get_settings
from move.db.queries.filter_options import account_choices, sport_choices
from move.db.queries.workout_detail import get_workout_detail
from move.db.queries.workout_list import list_workouts
from move.web.dependencies import DatabaseSession, VisibleWorkoutId
from move.web.templating import templates
from move.web.viewer import VisibleAccounts, current_viewer
from move.web.workout_filters import list_url, parse_workout_filter, sort_url
from move.web.workout_page import render_workout_page

HTTP_NOT_FOUND = 404

router = APIRouter(dependencies=[Depends(current_viewer)])


def display_zone() -> ZoneInfo:
    """The time zone in which the UI shows dates (Europe/Amsterdam)."""
    return ZoneInfo(get_settings().display_timezone)


@router.get("/workouts", response_class=HTMLResponse)
def workouts(request: Request, session: DatabaseSession, visible: VisibleAccounts) -> HTMLResponse:
    """Show the list. HTMX swaps only the #workouts part when a filter changes."""
    parameters = dict(request.query_params)
    page = list_workouts(session, parse_workout_filter(parameters, display_zone(), visible))
    context = {
        "page": page,
        "parameters": parameters,
        "list_url": list_url,
        "sort_url": sort_url,
        "accounts": account_choices(session, visible),
        "sports": sport_choices(session),
    }
    response = templates.TemplateResponse(request, "workouts.html", context)
    if request.headers.get("HX-Request"):
        response.headers["HX-Push-Url"] = list_url(parameters)
    return response


@router.get("/workouts/{workout_id}", response_class=HTMLResponse)
def workout(
    request: Request, session: DatabaseSession, workout_id: VisibleWorkoutId
) -> HTMLResponse:
    """Show one workout with its map, charts, zones and laps."""
    detail = get_workout_detail(session, workout_id)
    if detail is None:
        raise HTTPException(HTTP_NOT_FOUND, "Deze workout bestaat niet.")
    return render_workout_page(request, session, detail)
