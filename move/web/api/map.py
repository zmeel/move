"""JSON endpoints for the map page: summary, heatmap and route lines.

All three take the filters of the workouts list (sport, from, to) and the person (empty: all).
The heatmap and the lines also take the visible area (bbox=west,south,east,north) and the zoom.
"""

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from move.db.queries.people import list_people
from move.db.queries.workout_list import WorkoutFilter
from move.geo.bounds import parse_bounding_box
from move.geo.grid import MAX_ZOOM, MIN_ZOOM
from move.geo.heatmap import HeatSegment, heatmap_segments
from move.geo.overlap import map_summary
from move.geo.route_lines import RouteLine, route_lines
from move.web.api import map_schemas as schemas
from move.web.dependencies import DatabaseSession
from move.web.person_choice import map_accounts
from move.web.routes.workouts import display_zone
from move.web.viewer import VisibleAccounts, current_viewer
from move.web.workout_filters import parse_workout_filter

DEFAULT_ZOOM = 12
BBOX_HELP = "Visible area as west,south,east,north in degrees; without it, the whole world."
ZOOM_HELP = "Leaflet zoom level; the heatmap cells grow as it gets smaller."

router = APIRouter(prefix="/api/map", tags=["map"], dependencies=[Depends(current_viewer)])


def map_filter(
    request: Request, session: DatabaseSession, visible: VisibleAccounts
) -> WorkoutFilter:
    """Dependency: the workout filter from the query string, for everyone or one person."""
    parameters = dict(request.query_params)
    accounts = map_accounts(list_people(session, visible), parameters, visible)
    return parse_workout_filter(parameters, display_zone(), accounts)


MapFilter = Annotated[WorkoutFilter, Depends(map_filter)]


@router.get("/summary")
def summary(workout_filter: MapFilter, session: DatabaseSession) -> schemas.MapSummaryResponse:
    """Number of routes, their bounds, and whether two or more come within 25 m."""
    result = map_summary(session, workout_filter)
    bounds = schemas.MapBounds(**asdict(result.bounds)) if result.bounds else None
    return schemas.MapSummaryResponse(
        route_count=result.route_count, overlapping=result.overlapping, bounds=bounds
    )


def segment_row(segment: HeatSegment) -> schemas.SegmentRow:
    """A heatmap segment as a compact list: start, end and number of workouts."""
    start = (segment.start_latitude, segment.start_longitude)
    end = (segment.end_latitude, segment.end_longitude)
    return (*start, *end, segment.workout_count)


@router.get("/heatmap")
def heatmap(
    workout_filter: MapFilter,
    session: DatabaseSession,
    bbox: str | None = Query(None, description=BBOX_HELP),
    zoom: int = Query(DEFAULT_ZOOM, ge=MIN_ZOOM, le=MAX_ZOOM, description=ZOOM_HELP),
) -> schemas.HeatmapResponse:
    """Per step between neighbouring grid cells the number of different workouts (PostGIS)."""
    result = heatmap_segments(session, workout_filter, parse_bounding_box(bbox), zoom)
    segments = [segment_row(segment) for segment in result.segments]
    return schemas.HeatmapResponse(
        cell_size_m=result.cell_size_m, max_workouts=result.max_workouts, segments=segments
    )


def feature_from(line: RouteLine) -> schemas.RouteLineFeature:
    """A route line as a GeoJSON Feature."""
    properties = schemas.RouteLineProperties(
        workout_id=line.workout_id,
        start_time=line.start_time,
        sport_code=line.sport_code,
        sport_name=line.sport_name,
        account_name=line.account_name,
    )
    return schemas.RouteLineFeature(
        id=line.workout_id, geometry=line.geometry, properties=properties
    )


@router.get("/routes")
def routes(
    workout_filter: MapFilter,
    session: DatabaseSession,
    bbox: str | None = Query(None, description=BBOX_HELP),
    zoom: int = Query(DEFAULT_ZOOM, ge=MIN_ZOOM, le=MAX_ZOOM, description=ZOOM_HELP),
) -> schemas.RouteLineCollection:
    """The newest routes in the area as separate lines (at most 500), simplified for the zoom."""
    result = route_lines(session, workout_filter, parse_bounding_box(bbox), zoom)
    features = [feature_from(line) for line in result.lines]
    return schemas.RouteLineCollection(features=features, truncated=result.truncated)
