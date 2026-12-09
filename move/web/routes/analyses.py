"""The analyses screen: tabs for volume, intensity, load, guideline, condition and records."""

from datetime import datetime
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

from move.db.queries.filter_options import sport_choices
from move.web.analysed_person import AnalysedPerson
from move.web.analyses.request import TABS, parse_analysis_request
from move.web.analyses.tabs import page_data
from move.web.dependencies import DatabaseSession
from move.web.routes.workouts import display_zone
from move.web.templating import templates
from move.web.viewer import current_viewer

router = APIRouter(dependencies=[Depends(current_viewer)])
PERIOD_CHOICES = (("week", "Week"), ("month", "Maand"), ("year", "Jaar"))


def tab_url(parameters: dict[str, str], tab: str) -> str:
    """Link to another tab with the same filters."""
    kept = {name: value for name, value in parameters.items() if value and name != "tab"}
    return "/analyses?" + urlencode({**kept, "tab": tab})


@router.get("/analyses", response_class=HTMLResponse)
def analyses(request: Request, session: DatabaseSession, choice: AnalysedPerson) -> HTMLResponse:
    """Show one tab for one person, sport and period; Verkennen shows everyone visible."""
    zone = display_zone()
    today = datetime.now(zone).date()
    analysis = parse_analysis_request(request.query_params, zone, today, choice.account_ids)
    context = {
        "people": choice.people,
        "chosen_person_key": choice.key,
        "analysis": analysis,
        "data": page_data(session, analysis, choice.people, zone),
        "tabs": [(code, label, tab_url(analysis.parameters, code)) for code, label in TABS],
        "parameters": analysis.parameters,
        "sports": sport_choices(session),
        "periods": PERIOD_CHOICES,
    }
    return templates.TemplateResponse(request, "analyses.html", context)
