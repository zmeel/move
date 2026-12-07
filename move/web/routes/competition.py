"""The competition screen: who does the most hours of sport this calendar year (all sports)."""

from datetime import datetime

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

from move.analysis.competition import competition_lines, days_shown
from move.db.queries.competition import (
    yearly_sport_days,
    yearly_sport_totals,
    years_with_workouts,
)
from move.db.queries.filter_options import sport_choices
from move.db.queries.people import list_people
from move.web.competition_page import Season, competition_context
from move.web.competition_sports import SUMMARY_SPORTS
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
    names = {person.user_id: person.name for person in list_people(session, None)}
    sport_days = yearly_sport_days(session, chosen, zone, names)
    season = Season(chosen, days_shown(chosen, today), today)
    lines = competition_lines(names.values(), sport_days, season.days)
    context = {"year": chosen, "years": years, "season": season}
    totals = yearly_sport_totals(session, chosen, zone, names, list(SUMMARY_SPORTS))
    context.update(competition_context(lines, sport_choices(session), season, totals))
    return templates.TemplateResponse(request, "competition.html", context)
