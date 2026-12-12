"""Ask the Overpass API of OpenStreetMap for the roads along a route, with their tags.

The worker asks once per plan day, one request at a time with a pause in between, as the
public server's fair-use rules ask; tests never call it (they mock it with respx). Overpass
answers a query that ran out of time with status 200 and a 'remark', so that counts as failed.
"""

from dataclasses import dataclass

import httpx

from move import __version__

USER_AGENT = f"Move/{__version__} (personal trip planner)"
QUERY_TIMEOUT_S = 120  # what the server may spend on the query
HTTP_TIMEOUT_S = 180.0  # what Move waits for the answer
TRANSIENT_STATUS_CODES = frozenset({429, 502, 503, 504})
COORDINATE_DECIMALS = 6  # about 10 cm


class OverpassError(Exception):
    """The roads could not be fetched; transient errors are worth a later try."""

    def __init__(self, message: str, transient: bool) -> None:
        super().__init__(message)
        self.transient = transient


@dataclass(frozen=True)
class OsmWay:
    """A road from OpenStreetMap: its tags and its line as (lon, lat) pairs."""

    tags: dict[str, str]
    coordinates: list[tuple[float, float]]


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
        raise OverpassError(f"Overpass: {payload['remark'][:200]}", transient=True)
    ways = []
    for element in payload.get("elements", []):
        line = [(point["lon"], point["lat"]) for point in element.get("geometry") or []]
        if element.get("type") == "way" and len(line) >= 2:
            ways.append(OsmWay(element.get("tags", {}), line))
    return ways


def fetch_ways(
    http: httpx.Client, url: str, coordinates: list[tuple[float, float]], radius_m: int
) -> list[OsmWay]:
    """The roads within radius_m of the route, from the Overpass server at url."""
    try:
        response = http.post(url, data={"data": ways_query(coordinates, radius_m)})
    except httpx.TransportError as error:
        raise OverpassError(
            f"Overpass not reached: {type(error).__name__}", transient=True
        ) from error
    if response.status_code != httpx.codes.OK:
        transient = response.status_code in TRANSIENT_STATUS_CODES
        raise OverpassError(f"Overpass answered {response.status_code}", transient=transient)
    try:
        return parse_ways(response.json())
    except ValueError as error:
        raise OverpassError("Overpass answered no JSON", transient=True) from error
