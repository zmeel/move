"""Worker job: look up the surface of plan routes that wait for it, via Overpass and PostGIS.

Per day: ask Overpass for the roads within reach of the simplified route, classify each road,
match the route in pieces of about 25 m to the nearest road, smooth crossings and store the
stretches. One request at a time, with a pause between days. A day is tried at most
MAX_ATTEMPTS times; a busy server (transient error) ends the run, the next run tries again.
"""

import logging
import math
import time
from collections.abc import Callable
from contextlib import AbstractContextManager

import httpx
from sqlalchemy.orm import Session

from move.config import get_settings
from move.db.queries import plan_surfaces as queries
from move.db.session import get_session_factory
from move.osm.overpass import OsmWay, OverpassError, fetch_ways, overpass_client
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
QUERY_SIMPLIFY_DEG = 0.0001  # about 10 m: a short query, still within AROUND_RADIUS_M
AROUND_RADIUS_M = 35  # MATCH_DISTANCE_M plus what simplifying may move the line
METRES_PER_DEGREE_AT_60N = 55_660.0  # a degree of longitude at 60 degrees: the shortest one used
MAX_DAYS_PER_RUN = 20
PAUSE_BETWEEN_DAYS_S = 5.0
MAX_ATTEMPTS = 5

SessionFactory = Callable[[], AbstractContextManager[Session]]
logger = logging.getLogger(__name__)


def piece_count(length_m: float) -> int:
    """How many equal pieces of about PIECE_LENGTH_M the route is matched in."""
    return min(MAX_PIECES, max(1, math.ceil(length_m / PIECE_LENGTH_M)))


def match_route(
    session: Session, day_id: int, length_m: float, ways: list[OsmWay]
) -> list[SurfaceStretch]:
    """Stretches of one surface along the day's route, from the roads near it."""
    surfaces = [classify_way(way.tags) for way in ways]
    limits = queries.MatchLimits(MATCH_DISTANCE_M, MATCH_DISTANCE_M / METRES_PER_DEGREE_AT_60N)
    lines = [way.coordinates for way in ways]
    nearest = queries.nearest_ways(session, day_id, piece_count(length_m), lines, limits)
    pieces = [UNKNOWN if index is None else surfaces[index] for index in nearest]
    return stretches_of(smooth_pieces(pieces))


def look_up_day(sessions: SessionFactory, http: httpx.Client, url: str, day_id: int) -> None:
    """Fetch the roads along one day and store its surface (unless the route changed)."""
    with sessions() as session:
        route = queries.route_for_lookup(session, day_id, QUERY_SIMPLIFY_DEG)
    if route is None:
        return
    ways = fetch_ways(http, url, route.coordinates, AROUND_RADIUS_M)
    with sessions() as session:
        stretches = match_route(session, day_id, route.length_m, ways)
        if queries.store_stretches(session, day_id, route.route_hash, stretches):
            session.commit()


def record_failure(sessions: SessionFactory, day_id: int) -> None:
    """Count a failed look-up of the day."""
    with sessions() as session:
        queries.record_failure(session, day_id, MAX_ATTEMPTS)
        session.commit()


def try_day(sessions: SessionFactory, http: httpx.Client, url: str, day_id: int) -> bool:
    """Look one day up; False when the server is busy and the run should stop."""
    try:
        look_up_day(sessions, http, url, day_id)
    except OverpassError as error:
        logger.warning("Surface of plan day %s not looked up: %s", day_id, error)
        record_failure(sessions, day_id)
        return not error.transient
    except Exception:
        logger.exception("Surface of plan day %s could not be stored", day_id)
        record_failure(sessions, day_id)
    return True


def look_up_pending_surfaces(
    sessions: SessionFactory, http: httpx.Client, url: str, pause: Callable[[float], None]
) -> int:
    """Look up the days that wait for their surface; returns how many were tried."""
    with sessions() as session:
        day_ids = queries.pending_day_ids(session, MAX_DAYS_PER_RUN)
    for tried, day_id in enumerate(day_ids):
        if tried > 0:
            pause(PAUSE_BETWEEN_DAYS_S)
        if not try_day(sessions, http, url, day_id):
            return tried + 1
    return len(day_ids)


def surface_job() -> None:
    """Scheduled by the worker; does nothing when MOVE_SURFACE_LOOKUP is off."""
    settings = get_settings()
    if not settings.surface_lookup:
        return
    with overpass_client() as http:
        tried = look_up_pending_surfaces(
            get_session_factory(), http, settings.overpass_url, time.sleep
        )
    if tried:
        logger.info("Surface looked up for %s plan days", tried)
