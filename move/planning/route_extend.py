"""Make a route longer at its start or end in the route editor (Verlengen): BRouter finds the
roads from the place the start was dragged to, or from the end to the place the end was
dragged to; or a straight line. The new part is a new leg, with the surface of BRouter's roads.
Drawing a route (Tekenen) is making it longer at the end, place by place.
"""

from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from move.db.queries import route_geometry as geometry
from move.db.queries.route_geometry import Route
from move.planning.day_edits import DayEditError
from move.planning.reroute import MIN_SECTION_M, LatLon, ascent_m, flat_part, replaced
from move.planning.reroute_surface import Section
from move.planning.route_draft import WorkingRoute
from move.planning.route_pieces import FetchRoute, LegStyle, Piece, piece_between, pieces_shares

START, END = "start", "end"
SIDES = (START, END)
SIDE_FRACTION = {START: 0.0, END: 1.0}


@dataclass(frozen=True)
class ExtensionRequest:
    """Which end to make longer, the place to go to, and how to lay the new leg."""

    side: str
    place: LatLon
    style: LegStyle = field(default_factory=LegStyle)


@dataclass(frozen=True)
class Extension:
    """The new part of the route, before its start or after its end."""

    side: str
    piece: Piece


@dataclass(frozen=True)
class ExtensionSummary:
    """How much longer the route becomes, and the climbing of the new part (None without)."""

    added_m: float
    added_ascent_m: float | None
    surface: list[tuple[str, int]]  # (label, percent) of the new part; empty if not known


def plan_extension(
    session: Session, route: Route, request: ExtensionRequest, fetch: FetchRoute
) -> Extension:
    """The new leg from the place to the route's start, or from its end to the place."""
    (lat, lon), side = request.place, request.side
    edge = geometry.point_at(session, route, SIDE_FRACTION[side])
    ends = [(lon, lat, None), edge] if side == START else [edge, (lon, lat, None)]
    piece = piece_between(session, fetch, ends, request.style)
    if geometry.line_length_m(session, piece.route.coordinates) < MIN_SECTION_M:
        raise DayEditError("Kies een plek minstens 50 m verder.")
    return Extension(side, piece)


def summarize_extension(
    session: Session, extension: Extension, has_elevation: bool
) -> ExtensionSummary:
    """The length and climbing the new part adds."""
    coordinates = extension.piece.route.coordinates
    return ExtensionSummary(
        added_m=geometry.line_length_m(session, coordinates),
        added_ascent_m=ascent_m([point[2] for point in coordinates], has_elevation),
        surface=pieces_shares([extension.piece]),
    )


def extended(
    session: Session, working: WorkingRoute, has_elevation: bool, extension: Extension
) -> WorkingRoute:
    """The route with the new part before its start or after its end: an empty stretch at
    that end grows into the new part."""
    part = flat_part(extension.piece.route.coordinates, has_elevation)
    route = geometry.extended(session, working.route, part, at_start=extension.side == START)
    edge = Section(SIDE_FRACTION[extension.side], SIDE_FRACTION[extension.side])
    return replaced(session, working, edge, route, [extension.piece])
