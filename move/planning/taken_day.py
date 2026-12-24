"""A new day of a plan from a stretch of an inspiration route (Nieuwe dag tekenen): a copy of
it, as if imported, with what connects its stages. It is the last day of the plan.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from move.db.models import PlanDay
from move.planning.drawn_day import add_last_day
from move.planning.route_draft import WorkingRoute
from move.planning.route_pieces import FetchRoute, piece_legs
from move.planning.route_saving import apply_route
from move.planning.route_stretch import Point, stretch_between
from move.planning.take_over import TakeRequest
from move.planning.taken_pieces import connected

SOURCE_PREFIX = "inspiratie: "


@dataclass(frozen=True)
class TakeSource:
    """The inspiration route to take from: its name and its parts around the taps."""

    name: str
    parts: list[list[Point]]


def take_day(
    session: Session, plan_id: int, source: TakeSource, request: TakeRequest, fetch: FetchRoute
) -> PlanDay:
    """Add the stretch from the first tap to the second as a day named after the route. Its
    surface is looked up, as for an imported day."""
    lines = stretch_between(source.parts, request.first, request.second).lines
    pieces = connected(session, fetch, lines, request.style)
    has_elevation = any(point[2] is not None for line in lines for point in line)
    about = (source.name, SOURCE_PREFIX + source.name)
    day = add_last_day(session, plan_id, about, pieces, has_elevation=has_elevation)
    apply_route(session, day, WorkingRoute(day.route, None, piece_legs(pieces)))
    return day
