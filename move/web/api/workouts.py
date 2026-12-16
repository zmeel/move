"""JSON endpoints for workouts: the list, the chart series, DFA alpha1 and the route."""

from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Request

from move.analysis.dfa_windows import dfa_windows
from move.db.queries.dfa import rr_intervals
from move.db.queries.workout_detail import chart_samples, route_geojson
from move.db.queries.workout_list import list_workouts
from move.web.api.schemas import RouteFeature, WorkoutListItem, WorkoutListResponse
from move.web.chart_data import chart_series
from move.web.dependencies import DatabaseSession, VisibleWorkoutId
from move.web.routes.workouts import display_zone
from move.web.viewer import VisibleAccounts, current_viewer
from move.web.workout_filters import parse_workout_filter

HTTP_NOT_FOUND = 404
ALPHA1_DECIMALS = 3

router = APIRouter(
    prefix="/api/workouts", tags=["workouts"], dependencies=[Depends(current_viewer)]
)


@router.get("")
def workout_list(
    request: Request, session: DatabaseSession, visible: VisibleAccounts
) -> WorkoutListResponse:
    """Workouts filtered by account, sport and period (same parameters as /workouts)."""
    workout_filter = parse_workout_filter(dict(request.query_params), display_zone(), visible)
    page = list_workouts(session, workout_filter)
    items = [WorkoutListItem(**asdict(row)) for row in page.rows]
    return WorkoutListResponse(
        total=page.total, page=page.page, page_count=page.page_count, workouts=items
    )


@router.get("/{workout_id}/series")
def workout_series(
    session: DatabaseSession, workout_id: VisibleWorkoutId
) -> dict[str, list[float | None]]:
    """Heart rate, speed, elevation, cadence and power against elapsed time (max ~1000 points)."""
    samples = chart_samples(session, workout_id)
    series = {
        "hr_bpm": [sample.hr for sample in samples],
        "speed_ms": [sample.speed_ms for sample in samples],
        "elevation_m": [sample.elevation_m for sample in samples],
        "cadence_per_min": [sample.cadence for sample in samples],
        "power_w": [sample.power_w for sample in samples],
    }
    return chart_series([sample.ts for sample in samples], series)


@router.get("/{workout_id}/dfa")
def workout_dfa(
    session: DatabaseSession, workout_id: VisibleWorkoutId
) -> dict[str, list[float | None]]:
    """Alpha1 and heart rate per two-minute window, at the middle of the window (seconds after
    the first beat); calculated from the RR intervals on request, empty without them."""
    windows = dfa_windows(rr_intervals(session, workout_id))
    return {
        "middle_s": [window.middle_s for window in windows],
        "alpha1": [rounded(window.alpha1, ALPHA1_DECIMALS) for window in windows],
        "hr_bpm": [rounded(window.hr_bpm, 1) for window in windows],
    }


def rounded(value: float | None, decimals: int) -> float | None:
    """The value rounded for JSON, or None."""
    return None if value is None else round(value, decimals)


@router.get("/{workout_id}/route")
def workout_route(session: DatabaseSession, workout_id: VisibleWorkoutId) -> RouteFeature:
    """The route of the workout; 404 when it has no GPS."""
    geometry = route_geojson(session, workout_id)
    if geometry is None:
        raise HTTPException(HTTP_NOT_FOUND, "Deze workout heeft geen route.")
    return RouteFeature(geometry=geometry)
