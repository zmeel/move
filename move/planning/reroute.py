"""Change a stretch of a route in the route editor: between two places on it, through places
chosen on the map, along the roads BRouter finds (Verleggen); without places, the stretch is
taken out and its ends joined (Stuk eruit). Or turn the whole route around. The surface
follows (reroute_surface.py).
"""

from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy.orm import Session

from move.analysis.elevation import elevation_change
from move.db.queries import route_geometry as geometry
from move.db.queries.route_geometry import Route
from move.planning.day_edits import MAX_CLICK_DISTANCE_M, DayEditError
from move.planning.reroute_surface import (
    Section,
    followed_surface,
    mirrored_stretches,
    section_shares,
)
from move.planning.route_draft import WorkingRoute
from move.planning.route_surface import part_shares, part_stretches
from move.routing.brouter import BrouterError, BrouterRoute

MIN_SECTION_M = 50.0
MAX_VIA_POINTS = 5
STRAIGHT_JOIN_M = 50.0  # a stretch taken out whose ends lie this close is joined straight
LatLon = tuple[float, float]
FetchRoute = Callable[[list[tuple[float, float]]], BrouterRoute]  # (lon, lat) points in order


@dataclass(frozen=True)
class RerouteRequest:
    """The start and end of the stretch (on the route) and the places it should pass."""

    start: LatLon
    end: LatLon
    via: list[LatLon]


@dataclass(frozen=True)
class Reroute:
    """The stretch to replace, as fractions of the route, and the new line for it; straight:
    the ends of a stretch taken out were joined without BRouter."""

    section: Section
    route: BrouterRoute
    straight: bool = False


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


def straight_join(session: Session, route: Route, section: Section) -> BrouterRoute | None:
    """A straight line between the ends of the stretch, if they lie close together."""
    ends = [
        geometry.point_at(session, route, fraction) for fraction in (section.start, section.end)
    ]
    gap_m = geometry.line_length_m(session, ends)
    return BrouterRoute(ends, gap_m) if gap_m <= STRAIGHT_JOIN_M else None


def plan_reroute(
    session: Session, route: Route, request: RerouteRequest, fetch: FetchRoute
) -> Reroute:
    """The new line for the stretch, from its start through the places to its end."""
    if len(request.via) > MAX_VIA_POINTS:
        raise DayEditError(f"Kies hoogstens {MAX_VIA_POINTS} plekken om langs te gaan.")
    section = section_of(session, route, request)
    joined = None if request.via else straight_join(session, route, section)
    if joined is not None:
        return Reroute(section, joined, straight=True)
    ends = [
        geometry.point_at(session, route, fraction)[:2] for fraction in (section.start, section.end)
    ]
    try:
        return Reroute(
            section, fetch([ends[0], *[(lon, lat) for lat, lon in request.via], ends[1]])
        )
    except BrouterError as error:
        raise DayEditError(str(error)) from error


def ascent_m(elevations: list[float], has_elevation: bool) -> float | None:
    """The climbing along these elevations, as for whole days; None without real elevations."""
    return elevation_change(elevations).ascent_m if has_elevation and elevations else None


def summarize(
    session: Session, working: WorkingRoute, has_elevation: bool, reroute: Reroute
) -> RerouteSummary:
    """The stretch as it is and as it would become."""
    section, coordinates, route = reroute.section, reroute.route.coordinates, working.route
    old_elevations = geometry.elevations(session, route, section.start, section.end)
    return RerouteSummary(
        old_m=geometry.length_m(session, route, section.start, section.end),
        new_m=geometry.line_length_m(session, coordinates),
        old_ascent_m=ascent_m(old_elevations, has_elevation),
        new_ascent_m=ascent_m([point[2] for point in coordinates], has_elevation),
        old_surface=section_shares(working.surfaces or [], section),
        new_surface=part_shares(reroute.route.way_parts),
    )


def part_surface(reroute: Reroute) -> list | None:
    """The surface of the new line: BRouter's roads; unknown for a straight join; None if
    BRouter sent no roads."""
    if reroute.straight:
        return []
    return part_stretches(reroute.route.coordinates, reroute.route.way_parts) or None


def flat_part(coordinates: list, has_elevation: bool) -> str:
    """The new line in EWKT; elevation 0 on a route without real elevations."""
    return geometry.line_wkt(
        [(lon, lat, z if has_elevation else 0.0) for lon, lat, z in coordinates]
    )


def rerouted(
    session: Session, working: WorkingRoute, has_elevation: bool, reroute: Reroute
) -> WorkingRoute:
    """The route with the stretch replaced by the new line, and its surface."""
    section = reroute.section
    part = flat_part(reroute.route.coordinates, has_elevation)
    route = geometry.with_section(session, working.route, (section.start, section.end), part)
    lengths = (geometry.flat_length(session, working.route), geometry.flat_length(session, route))
    return WorkingRoute(
        route, followed_surface(working.surfaces, section, lengths, part_surface(reroute))
    )


def turned_around(session: Session, working: WorkingRoute) -> WorkingRoute:
    """The route the other way: start and end swap, the surface is mirrored."""
    surfaces = None if working.surfaces is None else mirrored_stretches(working.surfaces)
    return WorkingRoute(geometry.reversed_route(session, working.route), surfaces)
