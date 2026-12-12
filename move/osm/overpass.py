"""Ask the Overpass API of OpenStreetMap for the roads along a route, with their tags.

A long route is asked about in parts, one request at a time with a pause in between, as the
public server's fair-use rules ask; tests never call it (they mock it with respx). A busy
server (429, 5xx, no answer) is worth a later try. A query the server gave up on (status 200
with an error 'remark': out of time or memory) is a failure of that query.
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
MAX_POINTS_PER_QUERY = 300  # about 30 km of a winding route: a light query for the server
PAUSE_BETWEEN_REQUESTS_S = 5.0


class OverpassError(Exception):
    """The roads could not be fetched; a busy server says when to try again, if it does."""

    def __init__(self, message: str, busy: bool, retry_after_s: float | None = None) -> None:
        super().__init__(message)
        self.busy = busy
        self.retry_after_s = retry_after_s


@dataclass(frozen=True)
class OsmWay:
    """A road from OpenStreetMap: its id, its tags and its line as (lon, lat) pairs."""

    way_id: int
    tags: dict[str, str]
    coordinates: list[tuple[float, float]]


@dataclass
class OverpassServer:
    """Where to ask, and how to wait between requests (time.sleep; a list in tests)."""

    http: httpx.Client
    url: str
    pause: Callable[[float], None]
    requests_sent: int = 0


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
        raise OverpassError(f"Overpass: {payload['remark'][:200]}", busy=False)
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


def post_query(server: OverpassServer, query: str) -> dict:
    """Send one query, after a pause if one was sent before; the answer as JSON."""
    if server.requests_sent > 0:
        server.pause(PAUSE_BETWEEN_REQUESTS_S)
    server.requests_sent += 1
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


def coordinate_chunks(
    coordinates: list[tuple[float, float]], size: int
) -> list[list[tuple[float, float]]]:
    """The line in parts of at most size points; each part starts where the last one ended."""
    step = max(1, size - 1)
    last_start = max(1, len(coordinates) - 1)
    return [coordinates[start : start + size] for start in range(0, last_start, step)]


def fetch_ways(
    server: OverpassServer, coordinates: list[tuple[float, float]], radius_m: int
) -> list[OsmWay]:
    """The roads within radius_m of the route, each once, asked about in parts."""
    ways: dict[int, OsmWay] = {}
    for chunk in coordinate_chunks(coordinates, MAX_POINTS_PER_QUERY):
        for way in parse_ways(post_query(server, ways_query(chunk, radius_m))):
            ways.setdefault(way.way_id, way)
    return list(ways.values())
