"""The roads along a route in parts: slots, retries after a busy answer, halving (respx)."""

import httpx
import pytest
import respx

from move.osm.overpass import OverpassError, OverpassServer, overpass_client
from move.osm.road_fetch import BUSY_RETRY_WAIT_S, coordinate_chunks, fetch_ways
from tests.test_overpass import LINE, way
from tests.test_overpass_slots import FREE, STATUS_URL, URL

ROUTE = [*LINE, (4.2, 50.2), (4.3, 50.3)]


def answer(*way_ids: int) -> httpx.Response:
    """An Overpass answer with these ways."""
    return httpx.Response(200, json={"elements": [way(way_id, "track") for way_id in way_ids]})


def fetch(answers: list[httpx.Response], pauses: list[float]) -> list[int]:
    """Fetch ROUTE against these answers (slots always free); the ids of the ways found."""
    respx.get(STATUS_URL).mock(return_value=httpx.Response(200, text=FREE))
    respx.post(URL).mock(side_effect=answers)
    with overpass_client() as http:
        ways = fetch_ways(OverpassServer(http, URL, pauses.append), ROUTE, 35)
    return [item.way_id for item in ways]


def test_a_long_line_is_asked_about_in_parts_that_meet() -> None:
    points = [(float(index), 50.0) for index in range(7)]
    chunks = coordinate_chunks(points, 3)
    assert [[lon for lon, _ in chunk] for chunk in chunks] == [[0, 1, 2], [2, 3, 4], [4, 5, 6]]
    assert coordinate_chunks(points[:3], 3) == [points[:3]]


@respx.mock
def test_parts_go_out_when_a_slot_is_free_and_each_road_counts_once(monkeypatch) -> None:
    monkeypatch.setattr("move.osm.road_fetch.MAX_POINTS_PER_QUERY", 3)
    pauses: list[float] = []
    assert fetch([answer(1), answer(1, 2)], pauses) == [1, 2]
    assert pauses == []  # the server had a slot free each time


@respx.mock
def test_a_busy_answer_is_tried_again_after_a_wait() -> None:
    pauses: list[float] = []
    busy = httpx.Response(429, headers={"Retry-After": "60"})
    assert fetch([httpx.Response(504), busy, answer(3)], pauses) == [3]
    assert pauses == [BUSY_RETRY_WAIT_S, 60.0]


@respx.mock
def test_a_server_that_stays_busy_or_asks_for_a_long_wait_ends_the_fetch() -> None:
    pauses: list[float] = []
    with pytest.raises(OverpassError) as raised:
        fetch([httpx.Response(503)] * 3, pauses)
    assert raised.value.busy and pauses == [BUSY_RETRY_WAIT_S] * 2
    long_wait = httpx.Response(429, headers={"Retry-After": "900"})
    with pytest.raises(OverpassError):
        fetch([long_wait], pauses)
    assert pauses == [BUSY_RETRY_WAIT_S] * 2  # not 15 minutes inside one run


@respx.mock
def test_a_refused_query_is_not_tried_again() -> None:
    with pytest.raises(OverpassError) as raised:
        fetch([httpx.Response(400), answer(1)], [])
    assert not raised.value.busy and respx.calls.call_count == 2  # the status, then the query


@respx.mock
def test_a_part_the_server_gave_up_on_is_halved(monkeypatch) -> None:
    monkeypatch.setattr("move.osm.road_fetch.MIN_POINTS_PER_QUERY", 2)
    gave_up = httpx.Response(
        200, json={"elements": [], "remark": "runtime error: Query ran out of memory"}
    )
    assert fetch([gave_up, answer(1), answer(1, 2)], []) == [1, 2]
