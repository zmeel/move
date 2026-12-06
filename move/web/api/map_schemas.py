"""Shapes of the map's JSON answers. Coordinates are WGS 84 degrees, sizes in metres."""

from datetime import datetime

from pydantic import BaseModel


class MapBounds(BaseModel):
    """The box around all selected routes."""

    west: float
    south: float
    east: float
    north: float


class MapSummaryResponse(BaseModel):
    """How many routes match, where they are, and whether they overlap (then: heatmap)."""

    route_count: int
    overlapping: bool
    bounds: MapBounds | None


# start latitude, start longitude, end latitude, end longitude, number of different workouts
SegmentRow = tuple[float, float, float, float, int]


class HeatmapResponse(BaseModel):
    """Lines between neighbouring grid cells, with the number of different workouts on each."""

    cell_size_m: float
    max_workouts: int
    segments: list[SegmentRow]


class RouteLineProperties(BaseModel):
    """What the popup of a route shows."""

    workout_id: int
    start_time: datetime
    sport_code: str
    sport_name: str
    account_name: str


class RouteLineFeature(BaseModel):
    """One route as a GeoJSON Feature."""

    type: str = "Feature"
    id: int
    geometry: dict
    properties: RouteLineProperties


class RouteLineCollection(BaseModel):
    """The newest routes in the area; `truncated` when not all of them fit."""

    type: str = "FeatureCollection"
    features: list[RouteLineFeature]
    truncated: bool
