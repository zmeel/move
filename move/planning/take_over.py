"""Take over a stretch of an inspiration route in the route editor (Overnemen): it replaces the
part of the route it runs along, or comes before the start or after the end. The stretch is
copied point for point and connected to the route (taken_pieces.py).
"""

from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from move.db.models.plan_legs import FIXED
from move.db.queries import route_geometry as geometry
from move.db.queries.route_geometry import Route, RoutePosition
from move.planning.day_edits import DayEditError
from move.planning.reroute import MIN_SECTION_M, STRAIGHT_JOIN_M, Reroute, ascent_m, rerouted
from move.planning.reroute_surface import Section
from move.planning.route_draft import WorkingRoute
from move.planning.route_extend import END, SIDE_FRACTION, SIDES, START
from move.planning.route_pieces import FetchRoute, LegStyle
from move.planning.route_stretch import LatLon, Point, step_m, stretch_between, turned
from move.planning.taken_pieces import connected

REPLACE = "replace"
WHERE = (REPLACE, *SIDES)
ALONG_ROUTE_M = 5_000.0  # further from the route, a stretch does not run along it


@dataclass(frozen=True)
class TakeRequest:
    """The two taps on the inspiration route, where the stretch goes (None: Move suggests),
    whether to turn it around, and how to lay what connects it."""

    first: LatLon
    second: LatLon
    where: str | None = None
    turned: bool = False
    style: LegStyle = field(default_factory=LegStyle)


@dataclass(frozen=True)
class TakeOver:
    """The part of the route that changes, the new pieces, and what to say about them."""

    where: str
    reroute: Reroute
    replaceable: Section | None  # the part the stretch runs along, if any
    estimated: bool  # part of the stretch has no elevations of its own


@dataclass(frozen=True)
class TakeSummary:
    """What is taken over, connected and replaced, and the whole route before and after."""

    where: str
    taken_m: float
    connecting_m: float
    replaceable_m: float | None  # of the route alongside the stretch; None: it is not along it
    old_m: float
    new_m: float
    old_ascent_m: float | None
    new_ascent_m: float | None
    estimated: bool


def is_along(spot: RoutePosition) -> bool:
    """Whether a place lies along the route: not too far, and not past its start or end."""
    past_the_edge = spot.fraction in SIDE_FRACTION.values()
    limit_m = STRAIGHT_JOIN_M if past_the_edge else ALONG_ROUTE_M
    return spot.distance_from_route_m <= limit_m


def nearest_side(session: Session, route: Route, ends: list[Point]) -> str:
    """The start or the end of the route, whichever the stretch comes nearest to."""
    reach_m = {
        side: min(step_m(geometry.point_at(session, route, fraction), end) for end in ends)
        for side, fraction in SIDE_FRACTION.items()
    }
    return START if reach_m[START] < reach_m[END] else END


def replaced_section(session: Session, route: Route, spots: list[RoutePosition]) -> Section | None:
    """The part of the route between the two places; None if there is hardly any."""
    start, end = sorted(spot.fraction for spot in spots)
    if start == end or geometry.length_m(session, route, start, end) < MIN_SECTION_M:
        return None
    return Section(start, end)


def suggested(
    session: Session, route: Route, ends: list[Point], spots: list, replaceable: Section | None
) -> str:
    """Replace when both ends lie along the route, else the side the stretch comes nearest to."""
    if replaceable is not None and all(is_along(spot) for spot in spots):
        return REPLACE
    return nearest_side(session, route, ends)


def section_for(where: str, replaceable: Section | None) -> Section:
    """The part of the route that changes: empty at its start or end."""
    if where != REPLACE:
        return Section(SIDE_FRACTION[where], SIDE_FRACTION[where])
    if replaceable is None:
        raise DayEditError("Dit stuk loopt niet langs je route. Zet het aan het begin of het eind.")
    return replaceable


def in_direction(lines: list, request: TakeRequest, where: str, spots: list) -> list:
    """The lines the way they are ridden: a stretch that replaces a part of the route runs the
    way the route does, else from the first tap to the second; or the other way, if turned."""
    against = where == REPLACE and spots[0].fraction > spots[1].fraction
    return turned(lines) if against != request.turned else lines


def between_edges(
    session: Session, route: Route, section: Section, where: str, lines: list[list[Point]]
) -> list[list[Point]]:
    """The lines with the places of the route they have to reach, as lines of one point."""
    before = [] if where == START else [[geometry.point_at(session, route, section.start)]]
    after = [] if where == END else [[geometry.point_at(session, route, section.end)]]
    return [*before, *lines, *after]


def plan_take_over(
    session: Session, route: Route, inspiration: list, request: TakeRequest, fetch: FetchRoute
) -> TakeOver:
    """Which part of the route the stretch replaces, and its pieces."""
    lines = stretch_between(inspiration, request.first, request.second).lines
    ends = [lines[0][0], lines[-1][-1]]
    spots = [geometry.locate(session, route, lat, lon) for lon, lat, _ in ends]
    replaceable = replaced_section(session, route, spots)
    where = request.where or suggested(session, route, ends, spots, replaceable)
    section = section_for(where, replaceable)
    lines = in_direction(lines, request, where, spots)
    joined = between_edges(session, route, section, where, lines)
    pieces = connected(session, fetch, joined, request.style)
    estimated = any(point[2] is None for line in lines for point in line)
    return TakeOver(where, Reroute(section, pieces), replaceable, estimated)


def summarize_take_over(
    session: Session, working: WorkingRoute, has_elevation: bool, take: TakeOver
) -> TakeSummary:
    """The lengths of the pieces, and the whole route before and after."""
    pieces, along = take.reroute.pieces, take.replaceable
    new = rerouted(session, working, has_elevation, take.reroute).route
    old_heights, new_heights = (geometry.elevations(session, each) for each in (working.route, new))
    return TakeSummary(
        where=take.where,
        taken_m=sum(piece.route.length_m for piece in pieces if piece.kind == FIXED),
        connecting_m=sum(piece.route.length_m for piece in pieces if piece.kind != FIXED),
        replaceable_m=geometry.length_m(session, working.route, along.start, along.end)
        if along
        else None,
        old_m=geometry.length_m(session, working.route),
        new_m=geometry.length_m(session, new),
        old_ascent_m=ascent_m(old_heights, has_elevation),
        new_ascent_m=ascent_m(new_heights, has_elevation),
        estimated=take.estimated and has_elevation,
    )
