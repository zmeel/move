"""Reading what a tool of the route editor asks for, and asking BRouter with the settings.

Places come as "lat,lon"; the places to pass as "lat,lon;lat,lon"; the side to make longer or
cut off as "start" or "end". The same fields serve the preview (a query string) and the change
(a form).
"""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager

from move.config import get_settings
from move.planning.reroute import FetchRoute, LatLon, RerouteRequest
from move.planning.route_extend import SIDES
from move.routing.brouter import BrouterRoute, brouter_client, fetch_route
from move.web.plan_forms import MAX_LATITUDE, MAX_LONGITUDE, parse_coordinate

PLACE_SEPARATOR = ";"
PLACE_PARTS = 2  # latitude and longitude


def parse_place(raw: str) -> LatLon | None:
    """(lat, lon) from "lat,lon", or None if it is not a place on earth."""
    parts = raw.split(",")
    if len(parts) != PLACE_PARTS:
        return None
    lat, lon = parse_coordinate(parts[0], MAX_LATITUDE), parse_coordinate(parts[1], MAX_LONGITUDE)
    return None if lat is None or lon is None else (lat, lon)


def parse_reroute(fields: Mapping[str, str]) -> RerouteRequest | None:
    """The start, end and places to pass; None if any of them is missing or invalid."""
    start, end = parse_place(fields.get("start", "")), parse_place(fields.get("end", ""))
    raw_via = [raw for raw in fields.get("via", "").split(PLACE_SEPARATOR) if raw.strip()]
    via = [parse_place(raw) for raw in raw_via]
    if start is None or end is None or None in via:
        return None
    return RerouteRequest(start, end, via)


def parse_extension(fields: Mapping[str, str]) -> tuple[str, LatLon] | None:
    """The side to make longer (or cut off) and the place to go to (or cut at); None if either
    is missing or invalid."""
    side, place = fields.get("side", ""), parse_place(fields.get("place", ""))
    return None if side not in SIDES or place is None else (side, place)


@contextmanager
def brouter_fetch() -> Iterator[FetchRoute]:
    """A function that asks the BRouter server and profile of the settings for a route."""
    settings = get_settings()
    with brouter_client() as http:

        def fetch(points: list[tuple[float, float]]) -> BrouterRoute:
            return fetch_route(http, settings.brouter_url, settings.brouter_profile, points)

        yield fetch
