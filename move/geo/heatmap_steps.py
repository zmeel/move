"""Building blocks of the heatmap query: route points, steps between cells, cell positions.

Grid cells are numbered with whole numbers: floor(x / grid) and floor(y / grid) in Web Mercator.
Two points in a row on the same part of a route that fall in different cells are a step.
"""

from geoalchemy2 import Geometry
from geoalchemy2 import functions as geo
from sqlalchemy import (
    CTE,
    ColumnElement,
    Integer,
    Subquery,
    case,
    column,
    func,
    select,
    true,
    tuple_,
)
from sqlalchemy.dialects.postgresql import ARRAY

from move.db.models import Workout
from move.db.queries.workout_list import WorkoutFilter
from move.geo.bounds import BoundingBox
from move.geo.grid import WEB_MERCATOR_SRID
from move.geo.selection import WGS84_SRID, clipped_route, routes_in_box


def route_parts(workout_filter: WorkoutFilter, box: BoundingBox, detail_m: float) -> Subquery:
    """Each connected part of each route in the area (clipping can cut a route in parts)."""
    part = geo.ST_Dump(clipped_route(box, detail_m)).geom.label("part")
    return routes_in_box(workout_filter, box, Workout.id.label("workout_id"), part).subquery()


def cell_number(coordinate: ColumnElement, grid: float) -> ColumnElement:
    """The whole number of the grid cell that a Web Mercator coordinate falls in."""
    return func.floor(coordinate / grid).cast(Integer)


def route_points(
    workout_filter: WorkoutFilter, box: BoundingBox, detail_m: float, grid: float
) -> CTE:
    """Every point of every part, cut to at most one cell apart, with its order and its cell."""
    parts = route_parts(workout_filter, box, detail_m)
    numbered = select(parts.c.workout_id, func.row_number().over().label("part_id"), parts.c.part)
    numbered = numbered.subquery()
    dump_columns = (column("path", ARRAY(Integer)), column("geom", Geometry))
    dump = func.ST_DumpPoints(func.ST_Segmentize(numbered.c.part, grid))
    dump = dump.table_valued(*dump_columns).lateral("dump")
    x, y = func.ST_X(dump.c.geom), func.ST_Y(dump.c.geom)
    point_columns = (dump.c.path[1].label("point_index"), x.label("x"), y.label("y"))
    cells = (cell_number(x, grid).label("cell_x"), cell_number(y, grid).label("cell_y"))
    query = select(numbered.c.workout_id, numbered.c.part_id, *point_columns, *cells)
    return query.select_from(numbered.join(dump, true())).cte("route_points")


def previous_cells(points: CTE) -> Subquery:
    """Each point with the cell of the point before it on the same part (NULL for the first)."""
    window = {"partition_by": points.c.part_id, "order_by": points.c.point_index}
    previous_x = func.lag(points.c.cell_x).over(**window).label("previous_x")
    previous_y = func.lag(points.c.cell_y).over(**window).label("previous_y")
    columns = (points.c.workout_id, points.c.cell_x, points.c.cell_y, previous_x, previous_y)
    return select(*columns).subquery()


def steps_between_cells(points: CTE) -> Subquery:
    """Steps into another cell, with the two cells in a fixed order: A to B and B to A are one."""
    steps = previous_cells(points)
    current = tuple_(steps.c.cell_x, steps.c.cell_y)
    previous = tuple_(steps.c.previous_x, steps.c.previous_y)
    current_first = current < previous
    first_x = case((current_first, steps.c.cell_x), else_=steps.c.previous_x).label("first_x")
    first_y = case((current_first, steps.c.cell_y), else_=steps.c.previous_y).label("first_y")
    second_x = case((current_first, steps.c.previous_x), else_=steps.c.cell_x).label("second_x")
    second_y = case((current_first, steps.c.previous_y), else_=steps.c.cell_y).label("second_y")
    query = select(steps.c.workout_id, first_x, first_y, second_x, second_y)
    return query.where(steps.c.previous_x.is_not(None), current != previous).subquery()


def cell_positions(points: CTE) -> CTE:
    """Per cell the average position of the route points in it, in WGS 84: where lines meet."""
    average = func.ST_MakePoint(func.avg(points.c.x), func.avg(points.c.y))
    point = func.ST_Transform(func.ST_SetSRID(average, WEB_MERCATOR_SRID), WGS84_SRID)
    query = select(points.c.cell_x, points.c.cell_y, point.label("point"))
    return query.group_by(points.c.cell_x, points.c.cell_y).cte("cell_positions")
