"""The stored surface of plan routes, for the map: each stretch as a line with its distances."""

from dataclasses import dataclass

from sqlalchemy import ColumnElement, Subquery, func, select
from sqlalchemy.orm import Session

from move.db.models import PlanDay, PlanDaySurface

LINE_DECIMALS = 5  # about 1 m


@dataclass(frozen=True)
class StretchRow:
    """A stretch of one surface: where it starts on its day and how long it is, in metres."""

    day_id: int
    surface: str
    start_m: float
    length_m: float
    line: str  # GeoJSON


def route_part(start: ColumnElement, end: ColumnElement) -> ColumnElement:
    """The flat route of the day between two fractions."""
    return func.ST_LineSubstring(func.ST_Force2D(PlanDay.route), start, end)


def metres(line: ColumnElement) -> ColumnElement:
    """The length of a line over the ground."""
    return func.ST_Length(func.geography(line))


def stretch_lengths(plan_id: int, day_id: int | None, tolerance_deg: float) -> Subquery:
    """Per stretch: day, order, surface, length in metres and simplified line (GeoJSON)."""
    stretch = PlanDaySurface
    whole = route_part(stretch.start_fraction, stretch.end_fraction)
    line = func.ST_AsGeoJSON(func.ST_Simplify(whole, tolerance_deg), LINE_DECIMALS)
    query = (
        select(stretch.day_id, stretch.start_fraction, stretch.surface)
        .add_columns(metres(whole).label("length_m"), line.label("line"))
        .join(PlanDay, PlanDay.id == stretch.day_id)
        .where(PlanDay.plan_id == plan_id)
    )
    if day_id is not None:
        query = query.where(PlanDay.id == day_id)
    return query.subquery()


def stretch_rows(
    session: Session, plan_id: int, day_id: int | None, tolerance_deg: float
) -> list[StretchRow]:
    """The stretches of every day of the plan (or only day_id), in order along each day.

    A stretch starts where the ones before it end: they cover the day from 0 to 1.
    """
    rows = stretch_lengths(plan_id, day_id, tolerance_deg)
    in_order = {"partition_by": rows.c.day_id, "order_by": rows.c.start_fraction}
    start_m = func.sum(rows.c.length_m).over(**in_order) - rows.c.length_m
    query = select(rows.c.day_id, rows.c.surface, start_m, rows.c.length_m, rows.c.line)
    query = query.order_by(rows.c.day_id, rows.c.start_fraction)
    return [StretchRow(*row) for row in session.execute(query)]


def surface_totals_m(session: Session, day_id: int) -> dict[str, float]:
    """Metres of each surface on the day's route."""
    stretch = PlanDaySurface
    length = func.sum(metres(route_part(stretch.start_fraction, stretch.end_fraction)))
    query = (
        select(stretch.surface, length)
        .join(PlanDay, PlanDay.id == stretch.day_id)
        .where(stretch.day_id == day_id)
        .group_by(stretch.surface)
    )
    return {surface: length_m for surface, length_m in session.execute(query)}
