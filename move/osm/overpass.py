"""Ask the Overpass API of OpenStreetMap for the roads along a route, with their tags.

This module sends one query and reads its answer; road_fetch.py splits a route into parts,
waits for a free slot (slots.py) and tries again. Tests never call the server (respx). A busy
server (429, 5xx, no answer) is worth a later try. A query the server gave up on (status 200
with an error 'remark': out of time or memory) was too heavy: a smaller part may pass.
"""

from collections.abc import Callable
from dataclasses import dataclass

import httpx

from move import __version__

USER_AGENT = f"Move/{__version__} (personal trip planner)"
QUERY_TIMEOUT_S = 120  # what the server may spend on the query
HTTP_TIMEOUT_S = 180.0  # what Move waits for the answer
BUSY_STATUS_CODES = frozenset({429, 502, 503, 504})
COORDINATE_DECIMALS = 6  # about 10 cm


class OverpassError(Exception):
    """The roads could not be fetched; a busy server says when to try again, if it does."""

    def __init__(
        self, message: str, busy: bool, retry_after_s: float | None = None, too_heavy: bool = False
    ) -> None:
        super().__init__(message)
        self.busy, self.retry_after_s, self.too_heavy = busy, retry_after_s, too_heavy


@dataclass(frozen=True)
class OsmWay:
    """A road from OpenStreetMap: its id, its tags and its line as (lon, lat) pairs."""

    way_id: int
    tags: dict[str, str]
    coordinates: list[tuple[float, float]]


@dataclass
class OverpassServer:
    """Where to ask (the interpreter URL), and how to wait (time.sleep; a list in tests)."""

    http: httpx.Client
    url: str
    pause: Callable[[float], None]


def overpass_client() -> httpx.Client:
    """An HTTP client that names Move, as the Overpass usage policy asks."""
    return httpx.Client(timeout=HTTP_TIMEOUT_S, headers={"User-Agent": USER_AGENT})


def ways_query(coordinates: list[tuple[float, float]], radius_m: int) -> str:
    """Overpass QL: every way with a highway tag within radius_m of the line through the points."""
    points = ",".join(
        f"{lat:.{COORDINATE_DECIMALS}f},{lon:.{COORDINATE_DECIMALS}f}" for lon, lat in coordinates
    )
    settings = f"[out:json][timeout:{QUERY_TIMEOUT_S}];"
    return f"{settings}way(around:{radius_m},{points})[highway];out tags geom;"


def parse_ways(payload: dict) -> list[OsmWay]:
    """The ways in an Overpass JSON answer; ways without a line are left out."""
    if "error" in payload.get("remark", "").lower():
        raise OverpassError(f"Overpass: {payload['remark'][:200]}", busy=False, too_heavy=True)
    ways = []
    for element in payload.get("elements", []):
        line = [(point["lon"], point["lat"]) for point in element.get("geometry") or []]
        if element.get("type") == "way" and len(line) >= 2:
            ways.append(OsmWay(element["id"], element.get("tags", {}), line))
    return ways


def retry_after_s(response: httpx.Response) -> float | None:
    """The seconds a busy server asks to wait (Retry-After), if it says so in seconds."""
    value = response.headers.get("retry-after", "").strip()
    return float(value) if value.isdigit() else None


def send_query(server: OverpassServer, query: str) -> dict:
    """Send one query and return the answer as JSON; OverpassError when that fails."""
    try:
        response = server.http.post(server.url, data={"data": query})
    except httpx.TransportError as error:
        raise OverpassError(f"Overpass not reached: {type(error).__name__}", busy=True) from error
    if response.status_code != httpx.codes.OK:
        busy = response.status_code in BUSY_STATUS_CODES
        message = f"Overpass answered {response.status_code}"
        raise OverpassError(message, busy=busy, retry_after_s=retry_after_s(response))
    try:
        return response.json()
    except ValueError as error:
        raise OverpassError("Overpass answered no JSON", busy=True) from error
