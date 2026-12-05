"""Do the selected routes overlap? Then the map starts with the heatmap (SPEC section 9).

Two routes overlap when they come within 25 m of each other. With 5000 GPS points per route
an exact test on the spheroid took seconds per pair of loops, so the test runs on routes
simplified to OVERLAP_DETAIL_M, in Web Mercator, with 25 m stretched by 1 / cos(latitude) of
the route (the Mercator scale factor). The answer is exact to within about 2 m, and EXISTS
stops at the first overlapping pair (docs/performance.md).
"""

from dataclasses import dataclass

from sqlalchemy import CTE, and_, func, select
from sqlalchemy.orm import Session

from move.db.models import Workout
from move.db.queries.workout_list import WorkoutFilter
from move.geo.bounds import BoundingBox
from move.geo.grid import WEB_MERCATOR_SRID
from move.geo.selection import degrees_for, routes_query

OVERLAP_DISTANCE_M = 25.0
OVERLAP_DETAIL_M = 2.0  # simplification tolerance: small next to 25 m and to GPS error
MIN_ROUTES_TO_OVERLAP = 2


@dataclass(frozen=True)
class MapSummary:
    """How many routes match the filter, where they are, and whether they overlap."""

    route_count: int
    bounds: BoundingBox | None
    overlapping: bool


def simplified_routes(workout_filter: WorkoutFilter) -> CTE:
    """Selected routes, simplified and in Web Mercator, with 25 m in Mercator units per route."""
    line = func.ST_Transform(
        func.ST_Simplify(Workout.route, degrees_for(OVERLAP_DETAIL_M), True), WEB_MERCATOR_SRID
    )
    latitude = func.ST_Y(func.ST_Centroid(Workout.route))
    reach = OVERLAP_DISTANCE_M / func.cos(func.radians(latitude))
    columns = (Workout.id, line.label("line"), reach.label("reach"))
    return routes_query(workout_filter, *columns).cte("simplified").prefix_with("MATERIALIZED")


def routes_overlap(session: Session, workout_filter: WorkoutFilter) -> bool:
    """True when at least two selected routes come within 25 m of each other."""
    routes = simplified_routes(workout_filter)
    first, second = routes.alias("first_route"), routes.alias("second_route")
    near = and_(
        first.c.id < second.c.id,
        func.ST_DWithin(first.c.line, second.c.line, first.c.reach),
    )
    pairs = select(first.c.id).join(second, near)
    return bool(session.scalar(select(pairs.exists())))


def route_extent(session: Session, workout_filter: WorkoutFilter) -> tuple[int, BoundingBox | None]:
    """The number of selected routes and the box around all of them."""
    extent = func.ST_Extent(Workout.route)
    edges = (func.ST_XMin(extent), func.ST_YMin(extent), func.ST_XMax(extent), func.ST_YMax(extent))
    count, *box = session.execute(routes_query(workout_filter, func.count(), *edges)).one()
    return count, BoundingBox(*box) if count else None


def map_summary(session: Session, workout_filter: WorkoutFilter) -> MapSummary:
    """Summary used when the map opens or a filter changes."""
    count, bounds = route_extent(session, workout_filter)
    overlapping = count >= MIN_ROUTES_TO_OVERLAP and routes_overlap(session, workout_filter)
    return MapSummary(count, bounds, overlapping)
