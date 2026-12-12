"""Ask BRouter (brouter.de unless MOVE_BROUTER_URL says otherwise) for a route through points.

Used when someone changes a stretch of a plan day: only the start and end of that stretch and
the places it should pass are sent, when they ask. Tests never call the server (respx).
BRouter answers a request it cannot route with an error status and a line of text.
"""

from dataclasses import dataclass, field

import httpx

from move import __version__
from move.routing.brouter_ways import WayPart, parse_way_parts

USER_AGENT = f"Move/{__version__} (personal trip planner)"
HTTP_TIMEOUT_S = 30.0
COORDINATE_DECIMALS = 6  # about 10 cm
NOT_ON_A_ROAD = "not mapped"  # "from-position not mapped in existing datafile", via1-position ...
UNREACHABLE = "BRouter is nu niet bereikbaar. Probeer het later opnieuw."
UNREADABLE = "BRouter gaf een antwoord dat Move niet kan lezen."


class BrouterError(Exception):
    """No route; the message says why, in Dutch, for the person who asked."""


@dataclass(frozen=True)
class BrouterRoute:
    """The route: (lon, lat, elevation in m; 0 where BRouter has none), its length and its
    blocks of road with their tags (empty if BRouter sent none)."""

    coordinates: list[tuple[float, float, float]]
    length_m: float
    way_parts: list[WayPart] = field(default_factory=list)


def brouter_client() -> httpx.Client:
    """An HTTP client that names Move."""
    return httpx.Client(timeout=HTTP_TIMEOUT_S, headers={"User-Agent": USER_AGENT})


def route_parameters(points: list[tuple[float, float]], profile: str) -> dict[str, str]:
    """The query string: the (lon, lat) points in order, the profile, one route as GeoJSON."""
    lonlats = "|".join(
        f"{lon:.{COORDINATE_DECIMALS}f},{lat:.{COORDINATE_DECIMALS}f}" for lon, lat in points
    )
    return {"lonlats": lonlats, "profile": profile, "alternativeidx": "0", "format": "geojson"}


def refusal_text(body: str) -> str:
    """Why BRouter found no route, for people: its own text is technical English."""
    if NOT_ON_A_ROAD in body:
        return "Een punt ligt te ver van een weg die BRouter kent. Kies een plek op een weg."
    return "BRouter vond geen route via deze punten."


def parse_route(payload: object) -> BrouterRoute:
    """The line and length of the first route in a BRouter GeoJSON answer."""
    try:
        feature = payload["features"][0]
        coordinates = feature["geometry"]["coordinates"]
        length_m = float(feature["properties"]["track-length"])
        points = [(lon, lat, float(rest[0]) if rest else 0.0) for lon, lat, *rest in coordinates]
    except (KeyError, IndexError, TypeError, ValueError) as error:
        raise BrouterError(UNREADABLE) from error
    if len(points) < 2:
        raise BrouterError(UNREADABLE)
    return BrouterRoute(points, length_m, parse_way_parts(feature["properties"]))


def fetch_route(
    http: httpx.Client, url: str, profile: str, points: list[tuple[float, float]]
) -> BrouterRoute:
    """The route through the (lon, lat) points in order; BrouterError if there is none."""
    try:
        response = http.get(url, params=route_parameters(points, profile))
    except httpx.TransportError as error:
        raise BrouterError(UNREACHABLE) from error
    if response.status_code != httpx.codes.OK:
        raise BrouterError(refusal_text(response.text))
    try:
        payload = response.json()
    except ValueError as error:
        raise BrouterError(refusal_text(response.text)) from error
    return parse_route(payload)
