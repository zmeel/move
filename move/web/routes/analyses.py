"""The analyses screen: tabs for volume, intensity, load, guideline, condition and records."""

from datetime import datetime
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

from move.db.queries.filter_options import account_choices, sport_choices
from move.web.analyses.request import TABS, parse_analysis_request
from move.web.analyses.tabs import build_tab
from move.web.dependencies import DatabaseSession
from move.web.routes.workouts import display_zone
from move.web.templating import templates
from move.web.viewer import VisibleAccounts, current_viewer

router = APIRouter(dependencies=[Depends(current_viewer)])
PERIOD_CHOICES = (("week", "Week"), ("month", "Maand"), ("year", "Jaar"))


def tab_url(parameters: dict[str, str], tab: str) -> str:
    """Link to another tab with the same filters."""
    kept = {name: value for name, value in parameters.items() if value and name != "tab"}
    return "/analyses?" + urlencode({**kept, "tab": tab})


@router.get("/analyses", response_class=HTMLResponse)
def analyses(request: Request, session: DatabaseSession, visible: VisibleAccounts) -> HTMLResponse:
    """Show one tab of the analyses for the chosen account, sport and period."""
    zone = display_zone()
    today = datetime.now(zone).date()
    analysis = parse_analysis_request(request.query_params, zone, today, visible)
    context = {
        "analysis": analysis,
        "data": build_tab(session, analysis, zone),
        "tabs": [(code, label, tab_url(analysis.parameters, code)) for code, label in TABS],
        "parameters": analysis.parameters,
        "accounts": account_choices(session, visible),
        "sports": sport_choices(session),
        "periods": PERIOD_CHOICES,
    }
    return templates.TemplateResponse(request, "analyses.html", context)
