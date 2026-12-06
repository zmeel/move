"""Routes as separate lines, simplified to what the zoom level can show."""

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, func
from sqlalchemy.orm import Session

from move.db.models import Account, SportType, Workout
from move.db.queries.workout_list import WorkoutFilter
from move.geo.bounds import BoundingBox
from move.geo.grid import ground_pixel_size_m
from move.geo.selection import WGS84_SRID, clipped_route, routes_in_box

MAX_ROUTE_LINES = 500
GEOJSON_DECIMALS = 6  # about 0.1 m, more than GPS can tell


@dataclass(frozen=True)
class RouteLine:
    """One route with the details its popup shows; geometry is GeoJSON in WGS 84."""

    workout_id: int
    start_time: datetime
    sport_code: str
    sport_name: str
    account_name: str
    geometry: dict


@dataclass(frozen=True)
class RouteLines:
    """The newest routes in the area; truncated when there were more than MAX_ROUTE_LINES."""

    lines: list[RouteLine]
    truncated: bool


def simplified_geojson(box: BoundingBox, zoom: int) -> ColumnElement:
    """The visible part of the route, without detail smaller than one screen pixel."""
    simplified = clipped_route(box, ground_pixel_size_m(zoom, box.center_latitude))
    return func.ST_AsGeoJSON(func.ST_Transform(simplified, WGS84_SRID), GEOJSON_DECIMALS)


def line_from(row: Any) -> RouteLine | None:
    """Build a route line; None when nothing of the route is left inside the area."""
    geometry = json.loads(row.geojson) if row.geojson else None
    if not geometry or not geometry.get("coordinates", geometry.get("geometries")):
        return None
    return RouteLine(row.id, row.start_time, row.code, row.name_nl, row.display_name, geometry)


def route_lines(
    session: Session, workout_filter: WorkoutFilter, box: BoundingBox, zoom: int
) -> RouteLines:
    """The newest routes in the area as lines, at most MAX_ROUTE_LINES."""
    columns = (
        Workout.id,
        Workout.start_time,
        SportType.code,
        SportType.name_nl,
        Account.display_name,
    )
    query = routes_in_box(
        workout_filter, box, *columns, simplified_geojson(box, zoom).label("geojson")
    )
    query = query.order_by(Workout.start_time.desc()).limit(MAX_ROUTE_LINES + 1)
    rows = session.execute(query).all()
    lines = [line_from(row) for row in rows[:MAX_ROUTE_LINES]]
    return RouteLines([line for line in lines if line], len(rows) > MAX_ROUTE_LINES)
