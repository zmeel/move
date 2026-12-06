"""The map page: routes of the selected workouts, as a heatmap or as separate lines."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

from move.config import get_settings
from move.db.queries.filter_options import account_choices, sport_choices
from move.web.dependencies import DatabaseSession
from move.web.sport_colors import SPORT_COLORS
from move.web.templating import templates
from move.web.viewer import VisibleAccounts, current_viewer

router = APIRouter(dependencies=[Depends(current_viewer)])


@router.get("/map", response_class=HTMLResponse)
def map_page(request: Request, session: DatabaseSession, visible: VisibleAccounts) -> HTMLResponse:
    """Show the map; the browser fetches the routes from /api/map for the visible area."""
    context = {
        "parameters": dict(request.query_params),
        "accounts": account_choices(session, visible),
        "sports": sport_choices(session),
        "display_timezone": get_settings().display_timezone,
        "sport_colors": SPORT_COLORS,
    }
    return templates.TemplateResponse(request, "map.html", context)
