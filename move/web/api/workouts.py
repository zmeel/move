"""JSON endpoints for workouts: the list, the chart series and the route."""

from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Request

from move.db.queries.workout_detail import chart_samples, route_geojson
from move.db.queries.workout_list import list_workouts
from move.web.api.schemas import RouteFeature, WorkoutListItem, WorkoutListResponse
from move.web.chart_data import chart_series
from move.web.dependencies import DatabaseSession, VisibleWorkoutId
from move.web.routes.workouts import display_zone
from move.web.viewer import VisibleAccounts, current_viewer
from move.web.workout_filters import parse_workout_filter

HTTP_NOT_FOUND = 404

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


@router.get("/{workout_id}/route")
def workout_route(session: DatabaseSession, workout_id: VisibleWorkoutId) -> RouteFeature:
    """The route of the workout; 404 when it has no GPS."""
    geometry = route_geojson(session, workout_id)
    if geometry is None:
        raise HTTPException(HTTP_NOT_FOUND, "Deze workout heeft geen route.")
    return RouteFeature(geometry=geometry)
