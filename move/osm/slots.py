"""Wait for a free slot on the Overpass server before a query, as its /api/status tells.

The public server gives each address a few slots; after a query its slot stays taken for a
while, longer after a heavy query. /api/status says how many slots are free now, or in how
many seconds the next one is. A server without that page gets a fixed pause instead.
"""

import re

import httpx

from move.osm.overpass import OverpassError, OverpassServer

STATUS_TIMEOUT_S = 10.0
FALLBACK_PAUSE_S = 5.0  # a server that does not tell
SLOT_MARGIN_S = 1.0  # the status counts in whole seconds
MAX_SLOT_WAIT_S = 300.0  # longer: the server counts as busy and the run ends
FREE_NOW = re.compile(r"(\d+) slots? available now")
FREE_IN = re.compile(r"in (-?\d+) seconds?")
NO_LIMIT = re.compile(r"Rate limit: 0\b")


def status_url(interpreter_url: str) -> str:
    """The status page next to the interpreter: .../api/interpreter becomes .../api/status."""
    return interpreter_url.rstrip("/").rsplit("/", 1)[0] + "/status"


def seconds_until_slot(status: str) -> float | None:
    """0 if a slot is free now, else the seconds until the first one; None if not understood."""
    free_now = FREE_NOW.search(status)
    if NO_LIMIT.search(status) or (free_now and int(free_now.group(1)) > 0):
        return 0.0
    waits = [max(0, int(seconds)) for seconds in FREE_IN.findall(status)]
    return float(min(waits)) if waits else None


def read_status(server: OverpassServer) -> str | None:
    """The text of the status page, or None when the server has none or does not answer."""
    try:
        response = server.http.get(status_url(server.url), timeout=STATUS_TIMEOUT_S)
    except httpx.TransportError:
        return None
    return response.text if response.status_code == httpx.codes.OK else None


def wait_for_slot(server: OverpassServer) -> None:
    """Pause until the server has a slot free; OverpassError (busy) if that takes too long."""
    status = read_status(server)
    seconds = None if status is None else seconds_until_slot(status)
    if seconds is None:
        server.pause(FALLBACK_PAUSE_S)
    elif seconds > MAX_SLOT_WAIT_S:
        message = f"No Overpass slot for {seconds:.0f} s"
        raise OverpassError(message, busy=True, retry_after_s=seconds)
    elif seconds > 0:
        server.pause(seconds + SLOT_MARGIN_S)
