"""Make a route shorter in the route editor (Inkorten): everything before a place on it, or
after it, goes. The surface and legs of the part kept stay.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from move.db.queries import route_geometry as geometry
from move.db.queries.route_geometry import Route
from move.planning.day_edits import MAX_CLICK_DISTANCE_M, DayEditError
from move.planning.legs import kept_legs
from move.planning.reroute import MIN_SECTION_M, LatLon
from move.planning.reroute_surface import Section, kept_stretches
from move.planning.route_draft import WorkingRoute
from move.planning.route_extend import START

MIN_KEPT_M = 100.0  # as a part of a split day (day_edits.MIN_PART_M)


@dataclass(frozen=True)
class TrimPlace:
    """A place on the route, as a fraction, and the metres before and after it."""

    fraction: float
    before_m: float
    after_m: float


def trim_place(session: Session, route: Route, place: LatLon) -> TrimPlace:
    """Where on the route to cut; refused far from the route or near its ends."""
    position = geometry.locate(session, route, *place)
    if position.distance_from_route_m > MAX_CLICK_DISTANCE_M:
        raise DayEditError("Kies een plek op de route.")
    before_m = geometry.length_m(session, route, 0.0, position.fraction)
    after_m = position.route_length_m - before_m
    if min(before_m, after_m) < MIN_SECTION_M:
        raise DayEditError("Kies een plek minstens 50 m van het begin en het eind.")
    return TrimPlace(position.fraction, before_m, after_m)


def kept_section(place: TrimPlace, side: str) -> Section:
    """The part of the route that stays when the start (or the end) is cut off at the place."""
    return Section(place.fraction, 1.0) if side == START else Section(0.0, place.fraction)


def removed_m(place: TrimPlace, side: str) -> float:
    """How much shorter the route gets."""
    return place.before_m if side == START else place.after_m


def trimmed(session: Session, working: WorkingRoute, place: TrimPlace, side: str) -> WorkingRoute:
    """The route without its start (or its end) up to the place."""
    kept_m = place.after_m if side == START else place.before_m
    if kept_m < MIN_KEPT_M:
        raise DayEditError("Er moet minstens 100 m route overblijven.")
    kept = kept_section(place, side)
    route = geometry.substring(session, working.route, kept.start, kept.end)
    return WorkingRoute(
        route, kept_stretches(working.surfaces, kept), kept_legs(working.legs, kept)
    )
