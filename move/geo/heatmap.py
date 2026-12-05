"""The heatmap, computed in PostGIS: per grid cell, the number of different workouts that pass.

Counting workouts instead of points means a slow walk does not make a place hotter than a
fast ride (SPEC section 9). Routes are simplified and then cut into pieces of one cell, so
each cell along the route gets a point, also where the watch recorded few points.
"""

from dataclasses import dataclass

from geoalchemy2 import functions as geo
from sqlalchemy import Subquery, func, select
from sqlalchemy.orm import Session

from move.db.models import Workout
from move.db.queries.workout_list import WorkoutFilter
from move.geo.bounds import BoundingBox
from move.geo.grid import heat_cell_size_m, mercator_grid_size
from move.geo.selection import WGS84_SRID, clipped_route, routes_in_box

SIMPLIFY_FRACTION_OF_CELL = 0.5  # detail smaller than half a cell does not change which cell is hit


@dataclass(frozen=True)
class HeatCell:
    """The centre of a grid cell and how many different workouts pass through it."""

    latitude: float
    longitude: float
    workout_count: int


@dataclass(frozen=True)
class Heatmap:
    """All cells with at least one workout, and the cell size on the ground."""

    cell_size_m: float
    cells: list[HeatCell]

    @property
    def max_workouts(self) -> int:
        """The highest number of workouts in one cell (0 without cells)."""
        return max((cell.workout_count for cell in self.cells), default=0)


def route_points_on_grid(
    workout_filter: WorkoutFilter, box: BoundingBox, cell_size_m: float, grid: float
) -> Subquery:
    """One row per point along each route, snapped to a grid of `grid` Web Mercator units."""
    simplified = clipped_route(box, cell_size_m * SIMPLIFY_FRACTION_OF_CELL)
    points = geo.ST_DumpPoints(func.ST_Segmentize(simplified, grid)).geom
    cell = func.ST_SnapToGrid(points, grid).label("cell")
    return routes_in_box(workout_filter, box, Workout.id.label("workout_id"), cell).subquery()


def workouts_per_cell(points: Subquery) -> Subquery:
    """Count different workouts per cell: a workout counts once, however many points it has."""
    workout_count = func.count(points.c.workout_id.distinct()).label("workout_count")
    return select(points.c.cell, workout_count).group_by(points.c.cell).subquery()


def heatmap_cells(
    session: Session, workout_filter: WorkoutFilter, box: BoundingBox, zoom: int
) -> Heatmap:
    """The heatmap of the routes in the area; cells grow as the map zooms out."""
    cell_size_m = heat_cell_size_m(zoom, box.center_latitude)
    grid = mercator_grid_size(cell_size_m, box.center_latitude)
    counts = workouts_per_cell(route_points_on_grid(workout_filter, box, cell_size_m, grid))
    centre = func.ST_Transform(counts.c.cell, WGS84_SRID)
    rows = session.execute(select(func.ST_Y(centre), func.ST_X(centre), counts.c.workout_count))
    return Heatmap(cell_size_m, [HeatCell(*row) for row in rows])
