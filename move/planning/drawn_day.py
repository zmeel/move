"""A new day drawn on the map (Nieuwe dag tekenen): from a start to an end, along the roads
BRouter finds (or straight), as the last day of the plan. It is one leg; the route editor
draws it further, place by place.
"""

from geoalchemy2 import WKTElement
from sqlalchemy.orm import Session

from move.db.models import PlanDay
from move.db.models.plan_legs import ROUTED
from move.db.queries.plan_days import next_position
from move.db.queries.route_geometry import WGS84
from move.planning.day_edits import DayEditError
from move.planning.reroute import MIN_SECTION_M, LatLon, flat_part
from move.planning.route_draft import WorkingRoute
from move.planning.route_pieces import (
    FetchRoute,
    LegStyle,
    Piece,
    piece_between,
    piece_legs,
    piece_surface,
)
from move.planning.route_saving import apply_route

DRAWN_NAME = "Getekende dag"
DRAWN_SOURCE = "Getekend in Move"


def first_piece(session: Session, ends: tuple[LatLon, LatLon], style: LegStyle, fetch):
    """The line from the start to the end; refused if they lie too close together."""
    points = [(lon, lat, None) for lat, lon in ends]
    piece = piece_between(session, fetch, points, style)
    if piece.route.length_m < MIN_SECTION_M:
        raise DayEditError("Kies een eind minstens 50 m van het begin.")
    return piece


def new_drawn_day(session: Session, plan_id: int, piece: Piece) -> PlanDay:
    """The day with the line as its route; elevations are real when BRouter laid it."""
    has_elevation = piece.kind == ROUTED
    ewkt = flat_part(piece.route.coordinates, has_elevation).split(";", 1)[1]
    day = PlanDay(plan_id=plan_id, position=next_position(session, plan_id), name=DRAWN_NAME)
    day.source_file, day.has_elevation = DRAWN_SOURCE, has_elevation
    day.route = WKTElement(ewkt, srid=WGS84)
    session.add(day)
    session.flush()
    return day


def draw_day(
    session: Session, plan_id: int, ends: tuple[LatLon, LatLon], style: LegStyle, fetch: FetchRoute
) -> PlanDay:
    """Add a day from the start to the end as the last day of the plan."""
    piece = first_piece(session, ends, style, fetch)
    day = new_drawn_day(session, plan_id, piece)
    apply_route(session, day, WorkingRoute(day.route, piece_surface([piece]), piece_legs([piece])))
    return day
