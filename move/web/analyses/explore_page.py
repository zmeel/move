"""Load the Verkennen tab: the workouts of everyone the viewer may see in the period."""

from datetime import timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from move.db.queries.explore_data import explore_workouts
from move.db.queries.filter_options import sport_choices
from move.db.queries.people import Person
from move.web.analyses.explore_groups import ExploreInputs
from move.web.analyses.explore_request import GROUPINGS, scatter_choice, time_choice
from move.web.analyses.explore_tab import GROUPING_NAMES, build_explore
from move.web.analyses.explore_variables import VARIABLES
from move.web.analyses.request import AnalysisRequest
from move.web.workout_filters import local_midnight_utc


def explore_data(
    session: Session, request: AnalysisRequest, people: list[Person], zone: ZoneInfo
) -> dict:
    """Both charts of the tab for the people the viewer may see, and the choices they offer."""
    account_ids = frozenset().union(*(person.account_ids for person in people))
    start = local_midnight_utc(request.first_day, zone)
    end = local_midnight_utc(request.last_day + timedelta(days=1), zone)
    workouts = explore_workouts(session, account_ids, (start, end), zone)
    sport_codes = {code for code, _ in sport_choices(session)}
    inputs = ExploreInputs(workouts, people, request.first_day, request.last_day, zone)
    time = time_choice(request.parameters, sport_codes)
    scatter = scatter_choice(request.parameters, sport_codes)
    return {
        **build_explore(inputs, time, scatter),
        "variables": VARIABLES,
        "groupings": [(code, GROUPING_NAMES[code].capitalize()) for code in GROUPINGS],
        "people_count": len(people),
    }
