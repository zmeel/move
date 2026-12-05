"""Which routes the map uses: the workout filter (account, sport, period) plus the visible area."""

from typing import Any

from sqlalchemy import ColumnElement, Select, func

from move.db.models import Workout
from move.db.queries.workout_list import WorkoutFilter, apply_filter, base_query
from move.geo.bounds import BoundingBox
from move.geo.grid import WEB_MERCATOR_SRID

WGS84_SRID = 4326


def envelope(box: BoundingBox) -> ColumnElement:
    """The bounding box as a PostGIS rectangle in WGS 84."""
    return func.ST_MakeEnvelope(box.west, box.south, box.east, box.north, WGS84_SRID)


def routes_query(workout_filter: WorkoutFilter, *columns: Any) -> Select:
    """Workouts that match the filter and have a route."""
    query = apply_filter(base_query(*columns), workout_filter)
    return query.where(Workout.route.is_not(None))


def routes_in_box(workout_filter: WorkoutFilter, box: BoundingBox, *columns: Any) -> Select:
    """Like routes_query, limited to routes whose bounding box touches the area (GiST index)."""
    return routes_query(workout_filter, *columns).where(Workout.route.op("&&")(envelope(box)))


def clipped_route(box: BoundingBox) -> ColumnElement:
    """The part of the route inside the area, projected to Web Mercator (metres at the equator)."""
    clipped = func.ST_ClipByBox2D(Workout.route, envelope(box))
    return func.ST_Transform(clipped, WEB_MERCATOR_SRID)
