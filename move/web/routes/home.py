"""Start page: the dashboard with this week, today's load, the guideline and the sync status."""

from datetime import datetime

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

from move.db.queries.accounts import account_overviews
from move.web.analyses.request import parse_analysis_request
from move.web.analyses.tabs import load_inputs
from move.web.dashboard import build_dashboard
from move.web.dependencies import DatabaseSession
from move.web.routes.workouts import display_zone
from move.web.templating import templates
from move.web.viewer import VisibleAccounts, current_viewer

router = APIRouter(dependencies=[Depends(current_viewer)])


@router.get("/", response_class=HTMLResponse)
def home(request: Request, session: DatabaseSession, visible: VisibleAccounts) -> HTMLResponse:
    """Show the dashboard over the viewer's accounts; the period ends today (Europe/Amsterdam)."""
    zone = display_zone()
    today = datetime.now(zone).date()
    analysis = parse_analysis_request({"from": today.isoformat()}, zone, today, visible)
    context = {
        "overviews": account_overviews(session, visible),
        "dashboard": build_dashboard(load_inputs(session, analysis, zone)),
    }
    return templates.TemplateResponse(request, "home.html", context)
