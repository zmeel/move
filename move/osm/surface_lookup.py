"""Worker job: look up the surface of plan routes that wait for it, via Overpass and PostGIS.

Per day: ask Overpass for the roads within reach of the simplified route (without its first
and last PRIVATE_END_M, which may lie at home), classify each road, match the route in pieces
of about 25 m to the nearest road, smooth crossings and store the stretches. A failed day is
tried at most MAX_ATTEMPTS times. A part the server is busy for is tried again a few times
(road_fetch.py); if it stays busy, the run ends without counting it against the day, and the
job leaves the server alone for a while (backoff.py).
"""

import logging
import math
import time
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass

from sqlalchemy.orm import Session

from move.config import get_settings
from move.db.queries import plan_surfaces as queries
from move.db.session import get_session_factory
from move.osm.backoff import BusyBackoff
from move.osm.overpass import OsmWay, OverpassError, OverpassServer, overpass_client
from move.osm.road_fetch import fetch_ways
from move.planning.surfaces import (
    UNKNOWN,
    SurfaceStretch,
    classify_way,
    smooth_pieces,
    stretches_of,
)

PIECE_LENGTH_M = 25.0  # short enough for a short gravel stretch, long enough to match quickly
MAX_PIECES = 20_000  # 500 km
MATCH_DISTANCE_M = 20.0  # a planned route follows the road; further away is no match
MATCH_CANDIDATES = 10  # nearest ways by index (in degrees) that are measured in metres
QUERY_SIMPLIFY_DEG = 0.0001  # about 10 m: a short query, still within AROUND_RADIUS_M
AROUND_RADIUS_M = 35  # MATCH_DISTANCE_M plus what simplifying may move the line
PRIVATE_END_M = 200.0  # not sent to Overpass: a route may start or end at home
MAX_DAYS_PER_RUN = 20
MAX_ATTEMPTS = 5

SessionFactory = Callable[[], AbstractContextManager[Session]]
logger = logging.getLogger(__name__)
backoff = BusyBackoff()  # one worker process, one job at a time


@dataclass(frozen=True)
class RunResult:
    """How many days a run tried, and the busy answer that ended it, if one did."""

    tried: int
    busy: OverpassError | None = None


def piece_count(length_m: float) -> int:
    """How many equal pieces of about PIECE_LENGTH_M the route is matched in."""
    return min(MAX_PIECES, max(1, math.ceil(length_m / PIECE_LENGTH_M)))


def match_route(
    session: Session, day_id: int, length_m: float, ways: list[OsmWay]
) -> list[SurfaceStretch]:
    """Stretches of one surface along the day's route, from the roads near it."""
    surfaces = [classify_way(way.tags) for way in ways]
    limits = queries.MatchLimits(MATCH_DISTANCE_M, MATCH_CANDIDATES)
    lines = [way.coordinates for way in ways]
    nearest = queries.nearest_ways(session, day_id, piece_count(length_m), lines, limits)
    pieces = [UNKNOWN if index is None else surfaces[index] for index in nearest]
    return stretches_of(smooth_pieces(pieces))


def look_up_day(sessions: SessionFactory, server: OverpassServer, day_id: int) -> None:
    """Fetch the roads along one day and store its surface (unless the route changed)."""
    with sessions() as session:
        route = queries.route_for_lookup(session, day_id, QUERY_SIMPLIFY_DEG, PRIVATE_END_M)
    if route is None:
        return
    ways = fetch_ways(server, route.coordinates, AROUND_RADIUS_M)
    with sessions() as session:
        stretches = match_route(session, day_id, route.length_m, ways)
        if queries.store_stretches(session, day_id, route.route_hash, stretches):
            session.commit()


def record_failure(sessions: SessionFactory, day_id: int) -> None:
    """Count a failed look-up of the day."""
    with sessions() as session:
        queries.record_failure(session, day_id, MAX_ATTEMPTS)
        session.commit()


def try_day(sessions: SessionFactory, server: OverpassServer, day_id: int) -> OverpassError | None:
    """Look one day up; returns the busy answer that should end the run, if there was one."""
    try:
        look_up_day(sessions, server, day_id)
    except OverpassError as error:
        logger.warning("Surface of plan day %s not looked up: %s", day_id, error)
        if error.busy:
            return error  # not the day's fault: it keeps its attempts
        record_failure(sessions, day_id)
    except Exception:
        logger.exception("Surface of plan day %s could not be stored", day_id)
        record_failure(sessions, day_id)
    return None


def look_up_pending_surfaces(
    sessions: SessionFactory, server: OverpassServer, should_stop: Callable[[], bool]
) -> RunResult:
    """Look up the days that wait for their surface, until the server is busy or should_stop."""
    with sessions() as session:
        day_ids = queries.pending_day_ids(session, MAX_DAYS_PER_RUN)
    for tried, day_id in enumerate(day_ids):
        if should_stop():  # a back-up is to be restored: it waits for this job
            return RunResult(tried)
        busy = try_day(sessions, server, day_id)
        if busy is not None:
            return RunResult(tried + 1, busy)
    return RunResult(len(day_ids))


def remember_run(result: RunResult, now_s: float) -> None:
    """Leave the server alone for a while after a busy answer; log what was done."""
    if result.busy is None:
        backoff.calm()
        if result.tried:
            logger.info("Surface looked up for %s plan days", result.tried)
        return
    wait_s = backoff.busy(now_s, result.busy.retry_after_s)
    logger.warning("Overpass is busy; the surface lookup waits %.0f s", wait_s)


def surface_job(should_stop: Callable[[], bool] = lambda: False) -> None:
    """Scheduled by the worker; does nothing when MOVE_SURFACE_LOOKUP is off (the default)."""
    settings = get_settings()
    if not settings.surface_lookup or not backoff.may_ask(time.monotonic()):
        return
    with overpass_client() as http:
        server = OverpassServer(http, settings.overpass_url, time.sleep)
        result = look_up_pending_surfaces(get_session_factory(), server, should_stop)
    remember_run(result, time.monotonic())
