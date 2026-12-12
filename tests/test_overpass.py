"""The Overpass query and how its answers are read (plain data, no network)."""

import pytest

from move.osm.overpass import OverpassError, parse_ways, ways_query

LINE = [(4.0, 50.0), (4.1, 50.1)]


def way(way_id: int, highway: str) -> dict:
    """A way element as Overpass returns it with 'out tags geom'."""
    geometry = [{"lat": 50.0, "lon": 4.0}, {"lat": 50.1, "lon": 4.1}]
    return {"type": "way", "id": way_id, "tags": {"highway": highway}, "geometry": geometry}


def test_the_query_asks_for_roads_along_the_line_through_the_points() -> None:
    query = ways_query([(4.0, 50.0), (4.01, 50.005)], 35)
    assert query == (
        "[out:json][timeout:120];"
        "way(around:35,50.000000,4.000000,50.005000,4.010000)[highway];out tags geom;"
    )


def test_ways_without_a_line_are_left_out() -> None:
    payload = {
        "elements": [
            way(1, "track"),
            {"type": "way", "id": 2, "tags": {"highway": "path"},
             "geometry": [{"lat": 50.0, "lon": 4.0}]},
            {"type": "node", "id": 3, "geometry": [{"lat": 50.0, "lon": 4.0}]},
        ]
    }  # fmt: skip
    ways = parse_ways(payload)
    assert [(item.way_id, item.tags, item.coordinates) for item in ways] == [
        (1, {"highway": "track"}, LINE)
    ]


def test_a_query_that_ran_out_of_time_was_too_heavy_but_the_server_is_not_busy() -> None:
    with pytest.raises(OverpassError) as raised:
        parse_ways({"elements": [], "remark": "runtime error: Query timed out in query"})
    assert (raised.value.busy, raised.value.too_heavy) == (False, True)
