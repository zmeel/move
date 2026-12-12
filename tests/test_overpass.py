"""The Overpass query and how its answers are read (no network: respx or plain data)."""

import httpx
import pytest
import respx

from move.osm.overpass import OverpassError, fetch_ways, overpass_client, parse_ways, ways_query

URL = "https://overpass.test/api/interpreter"


def test_the_query_asks_for_roads_along_the_line_through_the_points() -> None:
    query = ways_query([(4.0, 50.0), (4.01, 50.005)], 35)
    assert query == (
        "[out:json][timeout:120];"
        "way(around:35,50.000000,4.000000,50.005000,4.010000)[highway];out tags geom;"
    )


def test_ways_without_a_line_are_left_out() -> None:
    payload = {
        "elements": [
            {"type": "way", "tags": {"highway": "track"},
             "geometry": [{"lat": 50.0, "lon": 4.0}, {"lat": 50.1, "lon": 4.1}]},
            {"type": "way", "tags": {"highway": "path"}, "geometry": [{"lat": 50.0, "lon": 4.0}]},
            {"type": "node", "geometry": [{"lat": 50.0, "lon": 4.0}, {"lat": 50.1, "lon": 4.1}]},
        ]
    }  # fmt: skip
    ways = parse_ways(payload)
    assert [(way.tags, way.coordinates) for way in ways] == [
        ({"highway": "track"}, [(4.0, 50.0), (4.1, 50.1)])
    ]


def test_a_query_that_ran_out_of_time_is_a_failure_worth_retrying() -> None:
    with pytest.raises(OverpassError) as raised:
        parse_ways({"elements": [], "remark": "runtime error: Query timed out in query"})
    assert raised.value.transient


@respx.mock
def test_a_refused_query_is_not_retried_but_a_busy_server_is() -> None:
    route = respx.post(URL)
    with overpass_client() as http:
        for status, transient in ((400, False), (504, True)):
            route.mock(return_value=httpx.Response(status))
            with pytest.raises(OverpassError) as raised:
                fetch_ways(http, URL, [(4.0, 50.0), (4.1, 50.1)], 35)
            assert raised.value.transient is transient
    assert b"data=" in route.calls.last.request.content
