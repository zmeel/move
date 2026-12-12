"""The support points (steunpunten) and legs of a route in the route editor: move a support
point and the legs next to it are laid again; take one out and its two legs become one; add
one on a leg; lay a leg again with another profile, or straight.

Only legs that are not fixed have support points that move: a fixed leg (as imported) is
changed with Verleggen, or laid again as a whole.
"""

from dataclasses import replace

from sqlalchemy.orm import Session

from move.db.models.plan_legs import FIXED, STRAIGHT
from move.db.queries import route_geometry as geometry
from move.planning.day_edits import MAX_CLICK_DISTANCE_M, DayEditError
from move.planning.legs import RouteLeg, is_movable, leg_section, neighbours
from move.planning.reroute import LatLon, Reroute
from move.planning.reroute_surface import Section
from move.planning.route_draft import WorkingRoute
from move.planning.route_pieces import FetchRoute, LegStyle, Point, piece_between

MIN_ANCHOR_GAP_M = 20.0  # a new support point lies at least this far from the next ones
NOT_MOVABLE = "Dit steunpunt ligt aan een vast stuk route. Verleg dat stuk eerst."


def leg_style(leg: RouteLeg) -> LegStyle:
    """How a leg was laid, to lay it again the same way."""
    if leg.kind == STRAIGHT or leg.profile is None:
        return LegStyle(straight=True)
    return LegStyle(profile=leg.profile)


def checked_anchor(legs: list[RouteLeg], index: int, *, inner: bool = False) -> None:
    """Refuse a support point that does not exist (or is the start or end) or cannot move."""
    lowest, highest = (1, len(legs) - 1) if inner else (0, len(legs))
    if not lowest <= index <= highest:
        raise DayEditError("Kies een steunpunt op de route.")
    if not is_movable(legs, index):
        raise DayEditError(NOT_MOVABLE)


def anchor_points(session: Session, working: WorkingRoute, index: int, place: LatLon):
    """The points the legs at support point index run through once it lies at the place."""
    legs, (lat, lon) = working.legs, place
    section = leg_section(legs, index)
    before = [geometry.point_at(session, working.route, section.start)] if index > 0 else []
    after = [geometry.point_at(session, working.route, section.end)] if index < len(legs) else []
    return [*before, (lon, lat, None), *after]


def moved_anchor(session: Session, working: WorkingRoute, change: tuple, fetch: FetchRoute):
    """The new line when support point index moves to the place: change is (index, place)."""
    index, place = change
    checked_anchor(working.legs, index)
    points = anchor_points(session, working, index, place)
    pieces = [
        piece_between(session, fetch, [start, end], leg_style(leg))
        for (start, end), leg in zip(pairs(points), neighbours(working.legs, index), strict=True)
    ]
    return Reroute(leg_section(working.legs, index), pieces)


def pairs(points: list[Point]) -> list[tuple[Point, Point]]:
    """Each point with the next one."""
    return list(zip(points, points[1:], strict=False))


def removed_anchor(session: Session, working: WorkingRoute, index: int, fetch: FetchRoute):
    """The new line when support point index goes: one leg, laid as the first of the two."""
    checked_anchor(working.legs, index, inner=True)
    section = leg_section(working.legs, index)
    ends = [geometry.point_at(session, working.route, at) for at in (section.start, section.end)]
    style = leg_style(working.legs[index - 1])
    return Reroute(section, [piece_between(session, fetch, ends, style)])


def relaid_leg(session: Session, working: WorkingRoute, change: tuple, fetch: FetchRoute):
    """The new line when leg index is laid again: change is (index, style)."""
    index, style = change
    if not 0 <= index < len(working.legs):
        raise DayEditError("Kies een stuk van de route.")
    leg = working.legs[index]
    section = Section(leg.start_fraction, leg.end_fraction)
    ends = [geometry.point_at(session, working.route, at) for at in (section.start, section.end)]
    return Reroute(section, [piece_between(session, fetch, ends, style)])


def anchor_fraction(session: Session, working: WorkingRoute, place: LatLon) -> float:
    """Where on the route a new support point goes; refused off the route."""
    position = geometry.locate(session, working.route, *place)
    if position.distance_from_route_m > MAX_CLICK_DISTANCE_M:
        raise DayEditError("Kies een plek op de route.")
    return position.fraction


def with_anchor(session: Session, working: WorkingRoute, place: LatLon) -> WorkingRoute:
    """The route with a support point added at the place: its leg becomes two, the same line."""
    fraction = anchor_fraction(session, working, place)
    index = next(at for at, leg in enumerate(working.legs) if fraction <= leg.end_fraction)
    leg = working.legs[index]
    if leg.kind == FIXED:
        raise DayEditError("Een steunpunt kan alleen op een getekend stuk. Verleg dit stuk eerst.")
    gaps = [geometry.length_m(session, working.route, *sorted((at, fraction)))
            for at in (leg.start_fraction, leg.end_fraction)]  # fmt: skip
    if min(gaps) < MIN_ANCHOR_GAP_M:
        raise DayEditError("Kies een plek verder van de steunpunten.")
    parts = [replace(leg, end_fraction=fraction), replace(leg, start_fraction=fraction)]
    legs = [*working.legs[:index], *parts, *working.legs[index + 1 :]]
    return WorkingRoute(working.route, working.surfaces, legs)
