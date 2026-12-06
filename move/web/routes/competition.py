"""The competition screen: who does the most hours of sport this calendar year (all sports)."""

from datetime import datetime

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

from move.analysis.competition import competition_lines, days_shown
from move.config import get_settings
from move.db.queries.competition import competitors, yearly_sport_days, years_with_workouts
from move.db.queries.filter_options import sport_choices
from move.web.competition_page import competition_context
from move.web.dependencies import DatabaseSession
from move.web.routes.workouts import display_zone
from move.web.templating import templates
from move.web.viewer import require_see_all

router = APIRouter(dependencies=[Depends(require_see_all)])


def year_choices(session: DatabaseSession, this_year: int) -> list[int]:
    """Years with workouts and the current year, newest first."""
    return sorted(set(years_with_workouts(session, display_zone())) | {this_year}, reverse=True)


@router.get("/competition", response_class=HTMLResponse)
def competition(
    request: Request, session: DatabaseSession, year: int | None = None
) -> HTMLResponse:
    """Standings and running hours per day for the chosen year (default: this year)."""
    zone = display_zone()
    today = datetime.now(zone).date()
    years = year_choices(session, today.year)
    chosen = year if year in years else today.year
    admin_name = get_settings().admin_username
    sport_days = yearly_sport_days(session, chosen, zone, admin_name)
    people = competitors(session, admin_name)
    lines = competition_lines(people, sport_days, days_shown(chosen, today))
    context = {"year": chosen, "years": years, "today": today}
    context.update(competition_context(lines, sport_choices(session), chosen))
    return templates.TemplateResponse(request, "competition.html", context)
