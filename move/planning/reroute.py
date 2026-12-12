"""Change a stretch of a plan day: between two places on its route, through places chosen on
the map, along the roads BRouter finds (Route wijzigen on the page of a day), or turn the whole
route around. Distance, climbing and surface follow; the route from before the last change is
kept, to undo it.
"""

from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy.orm import Session

from move.analysis.elevation import elevation_change
from move.db.models import PlanDay
from move.db.queries import plan_reroute as queries
from move.db.queries.plan_day_edits import locate_on_route, lock_day
from move.db.queries.plan_surface_edits import flat_lengths
from move.db.queries.plan_surfaces import PENDING
from move.planning.day_edits import MAX_CLICK_DISTANCE_M, DayEditError, update_climbing
from move.planning.reroute_surface import (
    Section,
    mirrored_stretches,
    rerouted_stretches,
    section_shares,
)
from move.planning.route_surface import part_shares, part_stretches
from move.routing.brouter import BrouterError, BrouterRoute

MIN_SECTION_M = 50.0
MAX_VIA_POINTS = 5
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
    """The stretch to replace, as fractions of the route, and the new route for it."""

    section: Section
    route: BrouterRoute


@dataclass(frozen=True)
class RerouteSummary:
    """The stretch before and after, to compare: length and ascent (None without elevation)."""

    old_m: float
    new_m: float
    old_ascent_m: float | None
    new_ascent_m: float | None
    old_surface: list[tuple[str, int]]  # (label, percent); empty if not known
    new_surface: list[tuple[str, int]]


def located(session: Session, day: PlanDay, place: LatLon) -> float:
    """The fraction of the route at the place, which must lie on (or near) the route."""
    position = locate_on_route(session, day.id, *place)
    if position.distance_from_route_m > MAX_CLICK_DISTANCE_M:
        raise DayEditError("Kies het begin en het eind van het stuk op de route.")
    return position.fraction


def section_of(session: Session, day: PlanDay, request: RerouteRequest) -> Section:
    """The stretch between the two places, in the order of the route."""
    start, end = sorted((located(session, day, request.start), located(session, day, request.end)))
    if queries.section_length_m(session, day.id, start, end) < MIN_SECTION_M:
        raise DayEditError("Kies een stuk route van minstens 50 m.")
    return Section(start, end)


def plan_reroute(
    session: Session, day: PlanDay, request: RerouteRequest, fetch: FetchRoute
) -> Reroute:
    """The new route for the stretch, from its start through the places to its end."""
    if len(request.via) > MAX_VIA_POINTS:
        raise DayEditError(f"Kies hoogstens {MAX_VIA_POINTS} plekken om langs te gaan.")
    section = section_of(session, day, request)
    via = [(lon, lat) for lat, lon in request.via]
    start = queries.point_at(session, day.id, section.start)
    end = queries.point_at(session, day.id, section.end)
    try:
        return Reroute(section, fetch([start, *via, end]))
    except BrouterError as error:
        raise DayEditError(str(error)) from error


def ascent_m(elevations: list[float], has_elevation: bool) -> float | None:
    """The climbing along these elevations, as for whole days; None without real elevations."""
    return elevation_change(elevations).ascent_m if has_elevation and elevations else None


def summarize(session: Session, day: PlanDay, reroute: Reroute) -> RerouteSummary:
    """The stretch as it is and as it would become."""
    section, coordinates = reroute.section, reroute.route.coordinates
    old_elevations = queries.section_elevations(session, day.id, section.start, section.end)
    return RerouteSummary(
        old_m=queries.section_length_m(session, day.id, section.start, section.end),
        new_m=queries.line_length_m(session, coordinates),
        old_ascent_m=ascent_m(old_elevations, day.has_elevation),
        new_ascent_m=ascent_m([point[2] for point in coordinates], day.has_elevation),
        old_surface=section_shares(queries.day_stretches(session, day.id), section),
        new_surface=part_shares(reroute.route.way_parts),
    )


def follow_surface(
    session: Session, day: PlanDay, replaced: Section, old_length: float, route: BrouterRoute
) -> None:
    """Move the surface around the new stretch along; the stretch gets the surface of BRouter's
    roads. Only without those (or without a surface yet) is the day looked up again."""
    stretches = queries.day_stretches(session, day.id)
    part_surface = part_stretches(route.coordinates, route.way_parts)
    if stretches:  # a day never looked up gets no stretches yet: they must cover it all
        new_length = flat_lengths(session, day.id)[day.id] or 1.0
        start = replaced.start * old_length / new_length
        new_part = Section(start, 1.0 - (1.0 - replaced.end) * old_length / new_length)
        moved = rerouted_stretches(stretches, replaced, new_part, part_surface)
        queries.replace_stretches(session, day.id, moved)
    if not (stretches and part_surface):
        day.surface_status, day.surface_attempts = PENDING, 0


def apply_reroute(session: Session, day: PlanDay, reroute: Reroute) -> None:
    """Replace the stretch by the new route; the day's route before it is kept for undo."""
    section = reroute.section
    old_length = flat_lengths(session, day.id)[day.id]
    coordinates = reroute.route.coordinates
    part = [(lon, lat, z if day.has_elevation else 0.0) for lon, lat, z in coordinates]
    new_route = queries.route_with_section(
        session, day.id, section.start, section.end, queries.line_wkt(part)
    )
    day.previous_route, day.route = day.route, new_route
    update_climbing(session, day)
    follow_surface(session, day, section, old_length, reroute.route)


def mirror_surface(session: Session, day_id: int) -> None:
    """Turn the stored surface around with the route; nothing needs looking up again."""
    stretches = queries.day_stretches(session, day_id)
    queries.replace_stretches(session, day_id, mirrored_stretches(stretches))


def reverse_day(session: Session, day: PlanDay) -> None:
    """Ride the day the other way: start and end swap. The route before is kept for undo."""
    lock_day(session, day)
    day.previous_route, day.route = day.route, queries.reversed_route(session, day.id)
    update_climbing(session, day)
    mirror_surface(session, day.id)


def undo_reroute(session: Session, day: PlanDay) -> bool:
    """Put back the route from before the last change; False if there is nothing to undo."""
    lock_day(session, day)
    if day.previous_route is None:
        return False
    was_turned_around = queries.is_reversed(session, day.id)
    day.route, day.previous_route = day.previous_route, None
    update_climbing(session, day)
    if was_turned_around:
        mirror_surface(session, day.id)
    else:
        queries.replace_stretches(session, day.id, [])
        day.surface_status, day.surface_attempts = PENDING, 0
    return True
