"""Make a plan day longer at its start or end: BRouter finds the roads from the old start or end
to the place it was dragged to (Route wijzigen on the page of a day). Distance, climbing and
surface (of BRouter's roads) follow as for a changed stretch, and the route from before is
kept, to undo it.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from move.db.models import PlanDay
from move.db.queries import plan_reroute as queries
from move.db.queries.plan_surface_edits import flat_lengths
from move.planning.day_edits import DayEditError, update_climbing
from move.planning.reroute import MIN_SECTION_M, FetchRoute, LatLon, ascent_m, follow_surface
from move.planning.reroute_surface import Section
from move.planning.route_surface import part_shares
from move.routing.brouter import BrouterError, BrouterRoute

START, END = "start", "end"
SIDES = (START, END)
SIDE_FRACTION = {START: 0.0, END: 1.0}


@dataclass(frozen=True)
class Extension:
    """The new part of the route, before its start or after its end."""

    side: str
    route: BrouterRoute


@dataclass(frozen=True)
class ExtensionSummary:
    """How much longer the day becomes, and the climbing of the new part (None without)."""

    added_m: float
    added_ascent_m: float | None
    surface: list[tuple[str, int]]  # (label, percent) of the new part; empty if not known


def plan_extension(
    session: Session, day: PlanDay, side: str, place: LatLon, fetch: FetchRoute
) -> Extension:
    """The roads from the place to the day's start, or from its end to the place."""
    lat, lon = place
    end_point = queries.point_at(session, day.id, SIDE_FRACTION[side])
    points = [(lon, lat), end_point] if side == START else [end_point, (lon, lat)]
    try:
        route = fetch(points)
    except BrouterError as error:
        raise DayEditError(str(error)) from error
    if queries.line_length_m(session, route.coordinates) < MIN_SECTION_M:
        raise DayEditError("Sleep het begin of het eind minstens 50 m verder.")
    return Extension(side, route)


def summarize_extension(session: Session, day: PlanDay, extension: Extension) -> ExtensionSummary:
    """The length and climbing the new part adds."""
    coordinates = extension.route.coordinates
    return ExtensionSummary(
        added_m=queries.line_length_m(session, coordinates),
        added_ascent_m=ascent_m([point[2] for point in coordinates], day.has_elevation),
        surface=part_shares(extension.route.way_parts),
    )


def apply_extension(session: Session, day: PlanDay, extension: Extension) -> None:
    """Put the new part before the start or after the end; the route before is kept for undo."""
    old_length = flat_lengths(session, day.id)[day.id]
    part = [
        (lon, lat, z if day.has_elevation else 0.0) for lon, lat, z in extension.route.coordinates
    ]
    new_route = queries.extended_route(
        session, day.id, queries.line_wkt(part), at_start=extension.side == START
    )
    day.previous_route, day.route = day.route, new_route
    update_climbing(session, day)
    edge = SIDE_FRACTION[extension.side]  # an empty stretch there grew into the new part
    follow_surface(session, day, Section(edge, edge), old_length, extension.route)
