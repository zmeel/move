"""Make a route longer at its start or end in the route editor (Verlengen): BRouter finds the
roads from the place the start was dragged to, or from the end to the place the end was
dragged to. The new part gets the surface of BRouter's roads.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from move.db.queries import route_geometry as geometry
from move.db.queries.route_geometry import Route
from move.planning.day_edits import DayEditError
from move.planning.reroute import (
    MIN_SECTION_M,
    FetchRoute,
    LatLon,
    Reroute,
    ascent_m,
    flat_part,
    part_surface,
)
from move.planning.reroute_surface import Section, followed_surface
from move.planning.route_draft import WorkingRoute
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
    """How much longer the route becomes, and the climbing of the new part (None without)."""

    added_m: float
    added_ascent_m: float | None
    surface: list[tuple[str, int]]  # (label, percent) of the new part; empty if not known


def plan_extension(
    session: Session, route: Route, side: str, place: LatLon, fetch: FetchRoute
) -> Extension:
    """The roads from the place to the route's start, or from its end to the place."""
    lat, lon = place
    end_point = geometry.point_at(session, route, SIDE_FRACTION[side])[:2]
    points = [(lon, lat), end_point] if side == START else [end_point, (lon, lat)]
    try:
        new_part = fetch(points)
    except BrouterError as error:
        raise DayEditError(str(error)) from error
    if geometry.line_length_m(session, new_part.coordinates) < MIN_SECTION_M:
        raise DayEditError("Sleep het begin of het eind minstens 50 m verder.")
    return Extension(side, new_part)


def summarize_extension(
    session: Session, extension: Extension, has_elevation: bool
) -> ExtensionSummary:
    """The length and climbing the new part adds."""
    coordinates = extension.route.coordinates
    return ExtensionSummary(
        added_m=geometry.line_length_m(session, coordinates),
        added_ascent_m=ascent_m([point[2] for point in coordinates], has_elevation),
        surface=part_shares(extension.route.way_parts),
    )


def extended(
    session: Session, working: WorkingRoute, has_elevation: bool, extension: Extension
) -> WorkingRoute:
    """The route with the new part before its start or after its end: an empty stretch at
    that end grows into the new part."""
    part = flat_part(extension.route.coordinates, has_elevation)
    route = geometry.extended(session, working.route, part, at_start=extension.side == START)
    lengths = (geometry.flat_length(session, working.route), geometry.flat_length(session, route))
    edge = Section(SIDE_FRACTION[extension.side], SIDE_FRACTION[extension.side])
    new_part = Reroute(edge, extension.route)
    return WorkingRoute(
        route, followed_surface(working.surfaces, edge, lengths, part_surface(new_part))
    )
