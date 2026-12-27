"""Which routes the map uses: the workout filter (account, sport, period) plus the visible area."""

from typing import Any

from sqlalchemy import ColumnElement, Select, func

from move.db.models import Workout
from move.db.queries.workout_list import WorkoutFilter, apply_filter, base_query
from move.geo.bounds import BoundingBox
from move.geo.grid import WEB_MERCATOR_SRID

WGS84_SRID = 4326
METRES_PER_DEGREE_LATITUDE = 111_320.0
LIGHT_DETAIL_M = 4.0  # from twice the 2 m of route_light on, its simplification does not show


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


def degrees_for(detail_m: float) -> float:
    """A distance in degrees that is never longer than detail_m on the ground.

    One degree of latitude is 111.32 km; a degree of longitude is shorter by cos(latitude).
    """
    return detail_m / METRES_PER_DEGREE_LATITUDE


def clipped_route(box: BoundingBox, detail_m: float) -> ColumnElement:
    """The part of the route inside the area, without detail smaller than detail_m, in Web Mercator.

    Simplifying before projecting keeps ST_Transform away from thousands of GPS points per route.
    """
    route = Workout.route_light if detail_m >= LIGHT_DETAIL_M else Workout.route
    clipped = func.ST_ClipByBox2D(route, envelope(box))
    simplified = func.ST_Simplify(clipped, degrees_for(detail_m), True)
    return func.ST_Transform(simplified, WEB_MERCATOR_SRID)
