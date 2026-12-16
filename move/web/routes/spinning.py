"""The spinning page: a session two people rode together, compared side by side."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

from move.analysis.joint_sessions import joint_sessions
from move.db.queries.people import list_people
from move.db.queries.spinning import pte_by_workout, spinning_workouts, trimp_by_workout
from move.web.competition_charts import colors_by_person
from move.web.dependencies import DatabaseSession
from move.web.routes.workouts import display_zone
from move.web.spinning_dfa import spinning_dfa_context
from move.web.spinning_measures import (
    PTE,
    TRIMP,
    SessionChartInput,
    outlier_count,
    session_chart,
)
from move.web.spinning_page import (
    Pair,
    TimeGrid,
    chosen_pair,
    ordered_pair,
    pair_key,
    session_label,
    spinning_context,
    time_grid,
)
from move.web.spinning_riders import Rider, RiderIdentity, load_rider
from move.web.templating import templates
from move.web.viewer import require_see_all

router = APIRouter(dependencies=[Depends(require_see_all)])


def load_riders(
    session: DatabaseSession, pair: Pair, names: dict[int | None, str], grid: TimeGrid
) -> list[Rider]:
    """Both riders of the session, each in their own colour (as on the competition page)."""
    colors = colors_by_person(sorted(names.values()))
    riders = []
    for workout in pair:
        who = RiderIdentity(names[workout.owner], colors[names[workout.owner]])
        riders.append(load_rider(session, workout, who, grid.start, display_zone()))
    return riders


def session_measure_charts(
    session: DatabaseSession, pairs: list[Pair], names: dict[int | None, str], chosen: str
) -> dict:
    """TRIMP and PTE charts of every joint session (chosen one highlighted), TRIMP outliers."""
    workout_ids = [workout.workout_id for pair in pairs for workout in pair]
    data = SessionChartInput(pairs, names, colors_by_person(sorted(names.values())), chosen)
    trimps = trimp_by_workout(session, workout_ids)
    ptes = pte_by_workout(session, workout_ids)
    return {
        "trimp_chart": session_chart(data, trimps, TRIMP, display_zone()),
        "pte_chart": session_chart(data, ptes, PTE, display_zone()),
        "trimp_outliers": outlier_count(trimps, TRIMP),
    }


@router.get("/spinning", response_class=HTMLResponse)
def spinning(request: Request, session: DatabaseSession) -> HTMLResponse:
    """Choose a joint session (default: the newest) and compare both workouts."""
    zone = display_zone()
    names = {person.user_id: person.name for person in list_people(session, None)}
    pairs = [ordered_pair(pair, names) for pair in joint_sessions(spinning_workouts(session))]
    pair = chosen_pair(pairs, request.query_params.get("session"))
    context = {
        "choices": [(pair_key(each), session_label(each, names, zone)) for each in pairs],
        "chosen_key": pair_key(pair) if pair else None,
    }
    if pair:
        grid = time_grid(*pair)
        riders = load_riders(session, pair, names, grid)
        context.update(spinning_context(riders, grid, zone))
        context.update(spinning_dfa_context(session, riders, grid, zone))
        context.update(session_measure_charts(session, pairs, names, pair_key(pair)))
    return templates.TemplateResponse(request, "spinning.html", context)
