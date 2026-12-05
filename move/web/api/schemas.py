"""Shapes of the JSON answers, so /docs describes them. All values are SI and UTC."""

from datetime import datetime

from pydantic import BaseModel


class WorkoutListItem(BaseModel):
    """One workout in the list."""

    id: int
    start_time: datetime
    account_name: str
    sport_code: str
    sport_name: str
    duration_s: float
    distance_m: float | None
    ascent_m: float | None
    avg_hr: int | None
    avg_speed_ms: float | None
    source: str
    was_cleaned: bool


class WorkoutListResponse(BaseModel):
    """A page of workouts."""

    total: int
    page: int
    page_count: int
    workouts: list[WorkoutListItem]


class RouteFeature(BaseModel):
    """The route as a GeoJSON Feature with a LineString in (longitude, latitude)."""

    type: str = "Feature"
    geometry: dict
    properties: dict = {}
