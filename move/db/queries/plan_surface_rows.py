"""The stored surface of plan routes, for the map: each stretch as a line with its distances."""

from dataclasses import dataclass

from sqlalchemy import ColumnElement, func, select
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


def stretch_columns(tolerance_deg: float) -> tuple[ColumnElement, ...]:
    """The columns of a StretchRow: day, surface, start and length in metres, simplified line."""
    stretch = PlanDaySurface
    whole = route_part(stretch.start_fraction, stretch.end_fraction)
    before = route_part(func.cast(0.0, stretch.start_fraction.type), stretch.start_fraction)
    line = func.ST_AsGeoJSON(func.ST_Simplify(whole, tolerance_deg), LINE_DECIMALS)
    return (stretch.day_id, stretch.surface, metres(before), metres(whole), line)


def stretch_rows(
    session: Session, plan_id: int, day_id: int | None, tolerance_deg: float
) -> list[StretchRow]:
    """The stretches of every day of the plan (or only day_id), in order along each day."""
    stretch = PlanDaySurface
    query = (
        select(*stretch_columns(tolerance_deg))
        .join(PlanDay, PlanDay.id == stretch.day_id)
        .where(PlanDay.plan_id == plan_id)
        .order_by(stretch.day_id, stretch.start_fraction)
    )
    if day_id is not None:
        query = query.where(PlanDay.id == day_id)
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
