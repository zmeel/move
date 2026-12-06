"""The heatmap, computed in PostGIS: per step between two neighbouring grid cells, the number of
different workouts that make that step.

Counting workouts instead of points means a slow walk does not make a place hotter than a
fast ride (SPEC section 9). Routes are simplified and cut into pieces of at most one cell, so
following points lie in the same or a neighbouring cell. Each cell is drawn at the average
position of the route points in it, so the lines follow the roads instead of the grid.
"""

from dataclasses import dataclass

from sqlalchemy import CTE, Select, Subquery, func, select
from sqlalchemy.orm import Session

from move.db.queries.workout_list import WorkoutFilter
from move.geo.bounds import BoundingBox
from move.geo.grid import heat_cell_size_m, mercator_grid_size
from move.geo.heatmap_steps import cell_positions, route_points, steps_between_cells

SIMPLIFY_FRACTION_OF_CELL = 0.5  # detail smaller than half a cell does not change which cell is hit


@dataclass(frozen=True)
class HeatSegment:
    """A line between two neighbouring cells, and how many different workouts go along it."""

    start_latitude: float
    start_longitude: float
    end_latitude: float
    end_longitude: float
    workout_count: int


@dataclass(frozen=True)
class Heatmap:
    """All segments with at least one workout, and the cell size on the ground."""

    cell_size_m: float
    segments: list[HeatSegment]

    @property
    def max_workouts(self) -> int:
        """The highest number of workouts on one segment (0 without segments)."""
        return max((segment.workout_count for segment in self.segments), default=0)


def workouts_per_step(steps: Subquery) -> Subquery:
    """Count different workouts per pair of cells: a workout counts once, also when it returns."""
    workout_count = func.count(steps.c.workout_id.distinct()).label("workout_count")
    cells = (steps.c.first_x, steps.c.first_y, steps.c.second_x, steps.c.second_y)
    return select(*cells, workout_count).group_by(*cells).subquery()


def segments_query(counts: Subquery, positions: CTE) -> Select:
    """Each counted step as a line from the position of its first cell to that of its second."""
    first = positions.alias("first_cell")
    second = positions.alias("second_cell")
    on_first = (counts.c.first_x == first.c.cell_x) & (counts.c.first_y == first.c.cell_y)
    on_second = (counts.c.second_x == second.c.cell_x) & (counts.c.second_y == second.c.cell_y)
    start = (func.ST_Y(first.c.point), func.ST_X(first.c.point))
    end = (func.ST_Y(second.c.point), func.ST_X(second.c.point))
    joined = counts.join(first, on_first).join(second, on_second)
    return select(*start, *end, counts.c.workout_count).select_from(joined)


def heatmap_segments(
    session: Session, workout_filter: WorkoutFilter, box: BoundingBox, zoom: int
) -> Heatmap:
    """The heatmap of the routes in the area; cells grow as the map zooms out."""
    cell_size_m = heat_cell_size_m(zoom, box.center_latitude)
    grid = mercator_grid_size(cell_size_m, box.center_latitude)
    detail_m = cell_size_m * SIMPLIFY_FRACTION_OF_CELL
    points = route_points(workout_filter, box, detail_m, grid)
    counts = workouts_per_step(steps_between_cells(points))
    rows = session.execute(segments_query(counts, cell_positions(points)))
    return Heatmap(cell_size_m, [HeatSegment(*row) for row in rows])
