"""The Overpass query and how its answers are read (no network: respx or plain data)."""

import httpx
import pytest
import respx

from move.osm.overpass import (
    PAUSE_BETWEEN_REQUESTS_S,
    OverpassError,
    OverpassServer,
    coordinate_chunks,
    fetch_ways,
    overpass_client,
    parse_ways,
    ways_query,
)

URL = "https://overpass.test/api/interpreter"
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


def test_a_query_that_ran_out_of_time_fails_but_the_server_is_not_busy() -> None:
    with pytest.raises(OverpassError) as raised:
        parse_ways({"elements": [], "remark": "runtime error: Query timed out in query"})
    assert not raised.value.busy


def test_a_long_line_is_asked_about_in_parts_that_meet() -> None:
    points = [(float(index), 50.0) for index in range(7)]
    chunks = coordinate_chunks(points, 3)
    assert [[lon for lon, _ in chunk] for chunk in chunks] == [[0, 1, 2], [2, 3, 4], [4, 5, 6]]
    assert coordinate_chunks(points[:3], 3) == [points[:3]]


@respx.mock
def test_parts_are_sent_with_a_pause_and_their_ways_counted_once(monkeypatch) -> None:
    monkeypatch.setattr("move.osm.overpass.MAX_POINTS_PER_QUERY", 2)
    answers = [{"elements": [way(1, "track")]}, {"elements": [way(1, "track"), way(2, "path")]}]
    route = respx.post(URL).mock(side_effect=[httpx.Response(200, json=a) for a in answers])
    pauses: list[float] = []
    with overpass_client() as http:
        ways = fetch_ways(OverpassServer(http, URL, pauses.append), [*LINE, (4.2, 50.2)], 35)
    assert [item.way_id for item in ways] == [1, 2]
    assert (route.call_count, pauses) == (2, [PAUSE_BETWEEN_REQUESTS_S])
    assert b"data=" in route.calls.last.request.content


@respx.mock
def test_a_refused_query_is_not_busy_but_a_busy_server_says_when_to_return() -> None:
    route = respx.post(URL)
    answers = [
        (httpx.Response(400), False, None),
        (httpx.Response(429, headers={"Retry-After": "90"}), True, 90.0),
        (httpx.Response(504), True, None),
    ]
    with overpass_client() as http:
        for answer, busy, retry_after_s in answers:
            route.mock(return_value=answer)
            with pytest.raises(OverpassError) as raised:
                fetch_ways(OverpassServer(http, URL, lambda _: None), LINE, 35)
            assert (raised.value.busy, raised.value.retry_after_s) == (busy, retry_after_s)
