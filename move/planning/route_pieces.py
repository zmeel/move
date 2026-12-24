"""The new line of a change in the route editor, as pieces: each found by BRouter with a
profile, or a straight line (a ferry, a path that is on no map). Each piece becomes a leg of
the route (legs.py), with the surface of its roads; a straight piece has no known surface.
"""

from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy.orm import Session

from move.config import DEFAULT_BROUTER_PROFILE, get_settings
from move.db.models.plan_legs import FIXED, ROUTED, STRAIGHT
from move.db.queries import route_geometry as geometry
from move.planning.day_edits import DayEditError
from move.planning.legs import WHOLE_ROUTE, RouteLeg
from move.planning.reroute_surface import Section, moved_part
from move.planning.route_surface import flat_distances, part_shares, part_stretches
from move.planning.surfaces import UNKNOWN_CLASS, SurfaceStretch
from move.routing.brouter import BrouterError, BrouterRoute

Point = tuple[float, float, float | None]  # lon, lat and elevation (None: a place on the map)
FetchRoute = Callable[[list[tuple[float, float]], str], BrouterRoute]  # (lon, lat), profile


@dataclass(frozen=True)
class LegStyle:
    """How new legs are laid: in a straight line, or by BRouter with this profile."""

    straight: bool = False
    profile: str = DEFAULT_BROUTER_PROFILE


@dataclass(frozen=True)
class Piece:
    """A piece of a new line and how it was laid (kind and profile, as for a leg)."""

    route: BrouterRoute
    kind: str
    profile: str | None = None


def straight_line(points: list[Point]) -> list[tuple[float, float, float]]:
    """The points with an elevation: a place on the map gets that of the other end (or 0)."""
    known = [z for _, _, z in points if z is not None]
    level = known[0] if known else 0.0
    return [(lon, lat, level if z is None else z) for lon, lat, z in points]


def straight_piece(session: Session, ends: list[Point]) -> Piece:
    """A straight line between two points."""
    line = straight_line(ends)
    return Piece(BrouterRoute(line, geometry.line_length_m(session, line)), STRAIGHT)


def piece_between(session: Session, fetch: FetchRoute, ends: list[Point], style: LegStyle):
    """The piece from one point to the next, laid as the style says."""
    if style.straight:
        return straight_piece(session, ends)
    try:
        route = fetch([(lon, lat) for lon, lat, _ in ends], style.profile)
    except BrouterError as error:
        raise DayEditError(str(error)) from error
    return Piece(route, ROUTED, style.profile)


def pieces_through(session: Session, fetch: FetchRoute, points: list[Point], style: LegStyle):
    """A piece from each point to the next."""
    return [
        piece_between(session, fetch, [start, end], style)
        for start, end in zip(points, points[1:], strict=False)
    ]


def joined_coordinates(pieces: list[Piece]) -> list[tuple[float, float, float]]:
    """The pieces as one line: where a piece starts at the end of the one before, once."""
    line: list[tuple[float, float, float]] = []
    for piece in pieces:
        coordinates = piece.route.coordinates
        same = line and line[-1][:2] == coordinates[0][:2]
        line.extend(coordinates[1:] if same else coordinates)
    return line


def piece_bounds(pieces: list[Piece]) -> list[tuple[float, float]]:
    """Where each piece starts and ends, as fractions of the joined line (flat, in degrees)."""
    lengths = [flat_distances(piece.route.coordinates)[-1] for piece in pieces]
    total, bounds, start = sum(lengths) or 1.0, [], 0.0
    for length in lengths:
        bounds.append((start / total, (start + length) / total))
        start += length
    return bounds


def piece_legs(pieces: list[Piece]) -> list[RouteLeg]:
    """A leg per piece, in fractions of the joined line."""
    return [
        RouteLeg(start, end, piece.kind, piece.profile)
        for (start, end), piece in zip(piece_bounds(pieces), pieces, strict=True)
    ]


def stays_unknown(piece: Piece) -> bool:
    """Whether nobody will find the surface of this piece: a straight line, or a copied line
    (Overnemen) while Move looks no surface up."""
    return piece.kind == STRAIGHT or (piece.kind == FIXED and not get_settings().surface_lookup)


def own_surface(piece: Piece) -> list[SurfaceStretch] | None:
    """The surface along the piece (fractions of the piece): unknown if it stays so, None if
    it is to be looked up (BRouter sent no roads, or the piece is a copied line)."""
    if stays_unknown(piece):
        return [SurfaceStretch(0.0, 1.0, UNKNOWN_CLASS, None)]
    return part_stretches(piece.route.coordinates, piece.route.way_parts) or None


def piece_surface(pieces: list[Piece]) -> list[SurfaceStretch] | None:
    """The surface of the joined line; None if it is not known for a piece."""
    stretches = []
    for (start, end), piece in zip(piece_bounds(pieces), pieces, strict=True):
        own = own_surface(piece)
        if own is None:
            return None
        moved = [moved_part(stretch, WHOLE_ROUTE, Section(start, end)) for stretch in own]
        stretches += [stretch for stretch in moved if stretch is not None]
    return stretches


def pieces_shares(pieces: list[Piece]) -> list[tuple[str, int]]:
    """(label, whole percent) per surface of the routed pieces, by BRouter's metres."""
    return part_shares([part for piece in pieces for part in piece.route.way_parts])
