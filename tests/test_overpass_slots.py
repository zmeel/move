"""Reading the Overpass status page: when the next slot is free (plain text, respx)."""

import httpx
import pytest
import respx

from move.osm.overpass import OverpassError, OverpassServer, overpass_client
from move.osm.slots import FALLBACK_PAUSE_S, seconds_until_slot, status_url, wait_for_slot

URL = "https://overpass.test/api/interpreter"
STATUS_URL = "https://overpass.test/api/status"
HEAD = "Connected as: 123456\nCurrent time: 2026-12-12T10:00:00Z\nAnnounced endpoint: none\n"
RUNNING = "Currently running queries (pid, space limit, time limit, start time):\n"
FREE = f"{HEAD}Rate limit: 2\n2 slots available now.\n{RUNNING}"
TAKEN = (
    f"{HEAD}Rate limit: 2\n"
    "Slot available after: 2026-12-12T10:00:42Z, in 42 seconds.\n"
    f"Slot available after: 2026-12-12T10:00:15Z, in 15 seconds.\n{RUNNING}"
)


def test_the_status_page_lies_next_to_the_interpreter() -> None:
    assert status_url(URL) == STATUS_URL
    assert status_url("https://overpass.test/api/interpreter/") == STATUS_URL


def test_the_status_says_when_the_first_slot_is_free() -> None:
    assert seconds_until_slot(FREE) == 0.0
    assert seconds_until_slot(TAKEN) == 15.0
    assert seconds_until_slot(f"{HEAD}Rate limit: 0\n{RUNNING}") == 0.0  # no limit at all
    one_free = (
        f"{HEAD}Rate limit: 2\n1 slots available now.\nSlot available after: x, in 9 seconds.\n"
    )
    assert seconds_until_slot(one_free) == 0.0
    assert seconds_until_slot("<html>Not here</html>") is None


@respx.mock
def test_the_worker_waits_for_the_slot_or_a_fixed_pause_without_status() -> None:
    status = respx.get(STATUS_URL)
    pauses: list[float] = []
    with overpass_client() as http:
        server = OverpassServer(http, URL, pauses.append)
        for answer in (httpx.Response(200, text=FREE), httpx.Response(200, text=TAKEN),
                       httpx.Response(404)):  # fmt: skip
            status.mock(return_value=answer)
            wait_for_slot(server)
    assert pauses == [16.0, FALLBACK_PAUSE_S]


@respx.mock
def test_no_slot_for_a_long_time_counts_as_a_busy_server() -> None:
    later = f"{HEAD}Rate limit: 2\nSlot available after: x, in 900 seconds.\n"
    respx.get(STATUS_URL).mock(return_value=httpx.Response(200, text=later))
    with overpass_client() as http, pytest.raises(OverpassError) as raised:
        wait_for_slot(OverpassServer(http, URL, lambda _: None))
    assert (raised.value.busy, raised.value.retry_after_s) == (True, 900.0)
