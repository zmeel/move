"""Reading what a tool of the route editor asks for, and asking BRouter with the settings.

Places come as "lat,lon"; the places to pass as "lat,lon;lat,lon"; the side to make longer or
cut off as "start" or "end"; how new legs are laid as "profile" (a BRouter profile, or
"straight" for a straight line, as the one choice in the editor's bar offers it) or with
"straight" ("1", as the popup of a leg sends it). The same fields serve the preview (a query
string) and the change (a form).
"""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager

from move.config import get_settings
from move.planning.reroute import LatLon, RerouteRequest
from move.planning.route_extend import SIDES, ExtensionRequest
from move.planning.route_pieces import FetchRoute, LegStyle
from move.planning.take_over import WHERE, TakeRequest
from move.routing.brouter import BrouterRoute, brouter_client, fetch_route
from move.routing.profiles import allowed_profile
from move.web.plan_forms import MAX_LATITUDE, MAX_LONGITUDE, parse_coordinate

PLACE_SEPARATOR = ";"
PLACE_PARTS = 2  # latitude and longitude
CHECKED = "1"
STRAIGHT_PROFILE = "straight"  # the option "Rechte lijn" of the choice for new legs


def parse_place(raw: str) -> LatLon | None:
    """(lat, lon) from "lat,lon", or None if it is not a place on earth."""
    parts = raw.split(",")
    if len(parts) != PLACE_PARTS:
        return None
    lat, lon = parse_coordinate(parts[0], MAX_LATITUDE), parse_coordinate(parts[1], MAX_LONGITUDE)
    return None if lat is None or lon is None else (lat, lon)


def parse_style(fields: Mapping[str, str]) -> LegStyle | None:
    """How to lay new legs; the profile of the settings if none is given; None if the profile
    is not one Move offers."""
    raw = fields.get("profile", "")
    straight = fields.get("straight", "") == CHECKED or raw == STRAIGHT_PROFILE
    default = get_settings().brouter_profile
    profile = allowed_profile("" if raw == STRAIGHT_PROFILE else raw, default)
    return None if profile is None else LegStyle(straight, profile)


def parse_reroute(fields: Mapping[str, str]) -> RerouteRequest | None:
    """The start, end and places to pass; None if any of them is missing or invalid."""
    start, end = parse_place(fields.get("start", "")), parse_place(fields.get("end", ""))
    raw_via = [raw for raw in fields.get("via", "").split(PLACE_SEPARATOR) if raw.strip()]
    via, style = [parse_place(raw) for raw in raw_via], parse_style(fields)
    if start is None or end is None or None in via or style is None:
        return None
    return RerouteRequest(start, end, via, style)


def parse_side_place(fields: Mapping[str, str]) -> tuple[str, LatLon] | None:
    """The side to cut off and the place to cut at; None if either is missing or invalid."""
    side, place = fields.get("side", ""), parse_place(fields.get("place", ""))
    return None if side not in SIDES or place is None else (side, place)


def parse_extension(fields: Mapping[str, str]) -> ExtensionRequest | None:
    """The side to make longer, the place to go to and how; None if any is invalid."""
    side_place, style = parse_side_place(fields), parse_style(fields)
    return None if side_place is None or style is None else ExtensionRequest(*side_place, style)


def parse_take_over(fields: Mapping[str, str]) -> TakeRequest | None:
    """The two taps on the inspiration route, where the stretch goes ("where"; empty: Move
    suggests) and whether it is turned around; None if anything is missing or invalid."""
    first, second = parse_place(fields.get("start", "")), parse_place(fields.get("end", ""))
    style, where = parse_style(fields), fields.get("where", "") or None
    if first is None or second is None or style is None or where not in (None, *WHERE):
        return None
    return TakeRequest(first, second, where, fields.get("turned", "") == CHECKED, style)


@contextmanager
def brouter_fetch() -> Iterator[FetchRoute]:
    """A function that asks the BRouter server of the settings for a route with a profile."""
    settings = get_settings()
    with brouter_client() as http:

        def fetch(points: list[tuple[float, float]], profile: str) -> BrouterRoute:
            return fetch_route(http, settings.brouter_url, profile, points)

        yield fetch
