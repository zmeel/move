"""Change a stretch of a route in the route editor: between two places on it, through places
chosen on the map, along the roads BRouter finds (Verleggen); without places, the stretch is
taken out and its ends joined (Stuk eruit). Or turn the whole route around. The surface
and the legs follow (reroute_surface.py, legs.py): from the start to each place and on to the
end is a new leg, laid by BRouter with a profile or straight (route_pieces.py).
"""

from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from move.analysis.elevation import elevation_change
from move.db.queries import route_geometry as geometry
from move.db.queries.route_geometry import Route
from move.planning.day_edits import MAX_CLICK_DISTANCE_M, DayEditError
from move.planning.legs import followed_legs, mirrored_legs
from move.planning.reroute_surface import (
    Section,
    followed_surface,
    mirrored_stretches,
    section_shares,
)
from move.planning.route_draft import WorkingRoute
from move.planning.route_pieces import (
    FetchRoute,
    LegStyle,
    Piece,
    Point,
    joined_coordinates,
    piece_legs,
    piece_surface,
    pieces_shares,
    pieces_through,
    straight_piece,
)

MIN_SECTION_M = 50.0
MAX_VIA_POINTS = 5
STRAIGHT_JOIN_M = 50.0  # a stretch taken out whose ends lie this close is joined straight
LatLon = tuple[float, float]


@dataclass(frozen=True)
class RerouteRequest:
    """The start and end of the stretch (on the route) and the places it should pass."""

    start: LatLon
    end: LatLon
    via: list[LatLon]
    style: LegStyle = field(default_factory=LegStyle)


@dataclass(frozen=True)
class Reroute:
    """The stretch to replace, as fractions of the route, and the pieces of the new line."""

    section: Section
    pieces: list[Piece]

    @property
    def coordinates(self) -> list[tuple[float, float, float]]:
        """The new line: (lon, lat, elevation) points."""
        return joined_coordinates(self.pieces)


@dataclass(frozen=True)
class RerouteSummary:
    """The stretch before and after, to compare: length and ascent (None without elevation)."""

    old_m: float
    new_m: float
    old_ascent_m: float | None
    new_ascent_m: float | None
    old_surface: list[tuple[str, int]]  # (label, percent); empty if not known
    new_surface: list[tuple[str, int]]


def located(session: Session, route: Route, place: LatLon) -> float:
    """The fraction of the route at the place, which must lie on (or near) the route."""
    position = geometry.locate(session, route, *place)
    if position.distance_from_route_m > MAX_CLICK_DISTANCE_M:
        raise DayEditError("Kies het begin en het eind van het stuk op de route.")
    return position.fraction


def section_of(session: Session, route: Route, request: RerouteRequest) -> Section:
    """The stretch between the two places, in the order of the route."""
    start, end = sorted(
        (located(session, route, request.start), located(session, route, request.end))
    )
    if geometry.length_m(session, route, start, end) < MIN_SECTION_M:
        raise DayEditError("Kies een stuk route van minstens 50 m.")
    return Section(start, end)


def section_points(session: Session, route: Route, section: Section) -> list[Point]:
    """(lon, lat, elevation) of the start and end of the stretch."""
    return [
        geometry.point_at(session, route, fraction) for fraction in (section.start, section.end)
    ]


def straight_join(session: Session, ends: list[Point]) -> Piece | None:
    """A straight line between the ends of a stretch taken out, if they lie close together."""
    piece = straight_piece(session, ends)
    return piece if piece.route.length_m <= STRAIGHT_JOIN_M else None


def plan_reroute(
    session: Session, route: Route, request: RerouteRequest, fetch: FetchRoute
) -> Reroute:
    """The new line for the stretch, from its start through the places to its end."""
    if len(request.via) > MAX_VIA_POINTS:
        raise DayEditError(f"Kies hoogstens {MAX_VIA_POINTS} plekken om langs te gaan.")
    section = section_of(session, route, request)
    start, end = section_points(session, route, section)
    joined = None if request.via else straight_join(session, [start, end])
    if joined is not None:
        return Reroute(section, [joined])
    via: list[Point] = [(lon, lat, None) for lat, lon in request.via]
    return Reroute(section, pieces_through(session, fetch, [start, *via, end], request.style))


def ascent_m(elevations: list[float], has_elevation: bool) -> float | None:
    """The climbing along these elevations, as for whole days; None without real elevations."""
    return elevation_change(elevations).ascent_m if has_elevation and elevations else None


def summarize(
    session: Session, working: WorkingRoute, has_elevation: bool, reroute: Reroute
) -> RerouteSummary:
    """The stretch as it is and as it would become."""
    section, coordinates, route = reroute.section, reroute.coordinates, working.route
    old_elevations = geometry.elevations(session, route, section.start, section.end)
    return RerouteSummary(
        old_m=geometry.length_m(session, route, section.start, section.end),
        new_m=geometry.line_length_m(session, coordinates),
        old_ascent_m=ascent_m(old_elevations, has_elevation),
        new_ascent_m=ascent_m([point[2] for point in coordinates], has_elevation),
        old_surface=section_shares(working.surfaces or [], section),
        new_surface=pieces_shares(reroute.pieces),
    )


def flat_part(coordinates: list, has_elevation: bool) -> str:
    """The new line in EWKT; elevation 0 on a route without real elevations."""
    return geometry.line_wkt(
        [(lon, lat, z if has_elevation else 0.0) for lon, lat, z in coordinates]
    )


def replaced(
    session: Session, working: WorkingRoute, section: Section, route: Route, pieces: list[Piece]
) -> WorkingRoute:
    """The working route after its section became the pieces, now the route given: the surface
    and the legs follow."""
    lengths = (geometry.flat_length(session, working.route), geometry.flat_length(session, route))
    surfaces = followed_surface(working.surfaces, section, lengths, piece_surface(pieces))
    return WorkingRoute(route, surfaces, followed_legs(working.legs, section, lengths,
                                                       piece_legs(pieces)))  # fmt: skip


def rerouted(
    session: Session, working: WorkingRoute, has_elevation: bool, reroute: Reroute
) -> WorkingRoute:
    """The route with the stretch replaced by the new line, its surface and its legs."""
    section = reroute.section
    part = flat_part(reroute.coordinates, has_elevation)
    route = geometry.with_section(session, working.route, (section.start, section.end), part)
    return replaced(session, working, section, route, reroute.pieces)


def turned_around(session: Session, working: WorkingRoute) -> WorkingRoute:
    """The route the other way: start and end swap, the surface and legs are mirrored."""
    surfaces = None if working.surfaces is None else mirrored_stretches(working.surfaces)
    route = geometry.reversed_route(session, working.route)
    return WorkingRoute(route, surfaces, mirrored_legs(working.legs))
