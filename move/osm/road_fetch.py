"""The roads along a whole route from Overpass: in parts, each sent when a slot is free.

A part the server is too busy for is tried again after a wait; a part it gave up on (too
heavy) is halved. Each road comes once, even when two parts found it.
"""

from move.osm.overpass import (
    OsmWay,
    OverpassError,
    OverpassServer,
    parse_ways,
    send_query,
    ways_query,
)
from move.osm.slots import MAX_SLOT_WAIT_S, wait_for_slot

MAX_POINTS_PER_QUERY = 1000  # 50 to 100 km of a simplified route
MIN_POINTS_PER_QUERY = 125  # a part the server gave up on is halved down to this
MAX_TRIES_PER_PART = 3
BUSY_RETRY_WAIT_S = 30.0  # after a busy answer without Retry-After, before the slot check


def coordinate_chunks(
    coordinates: list[tuple[float, float]], size: int
) -> list[list[tuple[float, float]]]:
    """The line in parts of at most size points; each part starts where the last one ended."""
    step = max(1, size - 1)
    last_start = max(1, len(coordinates) - 1)
    return [coordinates[start : start + size] for start in range(0, last_start, step)]


def ask_when_free(server: OverpassServer, query: str) -> list[OsmWay]:
    """Wait for a free slot, send the query and read the ways in the answer."""
    wait_for_slot(server)
    return parse_ways(send_query(server, query))


def ask_with_retries(server: OverpassServer, query: str) -> list[OsmWay]:
    """The query's ways; a busy answer is tried again after a wait, MAX_TRIES_PER_PART in all."""
    for _ in range(MAX_TRIES_PER_PART - 1):
        try:
            return ask_when_free(server, query)
        except OverpassError as error:
            wait_s = max(BUSY_RETRY_WAIT_S, error.retry_after_s or 0.0)
            if not error.busy or wait_s > MAX_SLOT_WAIT_S:
                raise
            server.pause(wait_s)
    return ask_when_free(server, query)


def ways_of_part(
    server: OverpassServer, part: list[tuple[float, float]], radius_m: int
) -> list[OsmWay]:
    """The ways near one part of the route; a part too heavy for the server is halved."""
    try:
        return ask_with_retries(server, ways_query(part, radius_m))
    except OverpassError as error:
        if not error.too_heavy or len(part) < 2 * MIN_POINTS_PER_QUERY:
            raise
    middle = len(part) // 2
    first_half = ways_of_part(server, part[: middle + 1], radius_m)
    return first_half + ways_of_part(server, part[middle:], radius_m)


def fetch_ways(
    server: OverpassServer, coordinates: list[tuple[float, float]], radius_m: int
) -> list[OsmWay]:
    """The roads within radius_m of the route, each once, asked about in parts."""
    ways: dict[int, OsmWay] = {}
    for part in coordinate_chunks(coordinates, MAX_POINTS_PER_QUERY):
        for way in ways_of_part(server, part, radius_m):
            ways.setdefault(way.way_id, way)
    return list(ways.values())
