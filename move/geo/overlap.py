"""Do the selected routes overlap? Then the map starts with the heatmap (SPEC section 9).

Two routes overlap when they come within 25 m of each other, measured on the spheroid
(ST_DWithin on geography). A cheap bounding-box test first uses the GiST index on routes.
"""

from dataclasses import dataclass

from geoalchemy2 import Geography
from sqlalchemy import and_, cast, func, select
from sqlalchemy.orm import Session, aliased

from move.db.models import Workout
from move.db.queries.workout_list import WorkoutFilter
from move.geo.bounds import BoundingBox
from move.geo.selection import routes_query

OVERLAP_DISTANCE_M = 25.0
# 0.002 degrees is at least 25 m in both directions up to about 83 degrees latitude.
OVERLAP_PREFILTER_DEG = 0.002
MIN_ROUTES_TO_OVERLAP = 2


@dataclass(frozen=True)
class MapSummary:
    """How many routes match the filter, where they are, and whether they overlap."""

    route_count: int
    bounds: BoundingBox | None
    overlapping: bool


def routes_overlap(session: Session, workout_filter: WorkoutFilter) -> bool:
    """True when at least two selected routes come within 25 m of each other."""
    selected_ids = routes_query(workout_filter, Workout.id)
    first, second = aliased(Workout), aliased(Workout)
    near = and_(
        first.id < second.id,
        first.route.op("&&")(func.ST_Expand(second.route, OVERLAP_PREFILTER_DEG)),
        func.ST_DWithin(
            cast(first.route, Geography), cast(second.route, Geography), OVERLAP_DISTANCE_M
        ),
    )
    pairs = select(first.id).join(second, near)
    pairs = pairs.where(first.id.in_(selected_ids), second.id.in_(selected_ids))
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
