"""A stretch of an inspiration route as pieces of a route of one's own: each line is a fixed
piece, as if imported. What lies between them is connected: straight over at most 50 m, else
laid as chosen for new legs (route_pieces.py).
"""

from itertools import pairwise

from sqlalchemy.orm import Session

from move.db.models.plan_legs import FIXED, STRAIGHT
from move.db.queries import route_geometry as geometry
from move.planning.day_edits import DayEditError
from move.planning.reroute import STRAIGHT_JOIN_M
from move.planning.route_heights import with_heights
from move.planning.route_pieces import FetchRoute, LegStyle, Piece, piece_between
from move.planning.route_stretch import Point, step_m
from move.routing.brouter import BrouterRoute

SAME_PLACE_M = 1.0
MAX_ROUTED_GAPS = 10  # each is a request to BRouter


def is_routed(gap: tuple[Point, Point], style: LegStyle) -> bool:
    """Whether BRouter has to find the way over this gap."""
    return not style.straight and step_m(*gap) > STRAIGHT_JOIN_M


def connection(
    session: Session, fetch: FetchRoute, gap: tuple[Point, Point], style: LegStyle
) -> list[Piece]:
    """The piece over the gap; none if there is no gap. Unknown heights are left to finished."""
    if step_m(*gap) <= SAME_PLACE_M:
        return []
    if is_routed(gap, style):
        return [piece_between(session, fetch, list(gap), style)]
    return [Piece(BrouterRoute(list(gap), 0.0), STRAIGHT)]


def fixed_piece(line: list[Point]) -> Piece:
    """The line as it is; its length and missing heights follow (finished)."""
    return Piece(BrouterRoute(line, 0.0), FIXED)


def finished(session: Session, pieces: list[Piece]) -> list[Piece]:
    """The pieces with every height known or estimated along the whole line, and their length."""
    points = [point for piece in pieces for point in piece.route.coordinates]
    heights, done, start = with_heights(points), [], 0
    for piece in pieces:
        end = start + len(piece.route.coordinates)
        line, start = heights[start:end], end
        length_m = geometry.line_length_m(session, line)
        route = BrouterRoute(line, length_m, piece.route.way_parts)
        done.append(Piece(route, piece.kind, piece.profile))
    return done


def connected(
    session: Session, fetch: FetchRoute, lines: list[list[Point]], style: LegStyle
) -> list[Piece]:
    """The lines in order with what connects them. A line of one point is a place on the route
    of one's own that the stretch has to reach: it is no piece itself."""
    gaps = [(line[-1], following[0]) for line, following in pairwise(lines)]
    if sum(is_routed(gap, style) for gap in gaps) > MAX_ROUTED_GAPS:
        raise DayEditError(
            f"Dit stuk heeft meer dan {MAX_ROUTED_GAPS} gaten tussen etappes. Kies een korter stuk."
        )
    pieces: list[Piece] = []
    for line, gap in zip(lines, [*gaps, None], strict=True):
        if len(line) > 1:
            pieces.append(fixed_piece(line))
        if gap is not None:
            pieces += connection(session, fetch, gap, style)
    return finished(session, pieces)
