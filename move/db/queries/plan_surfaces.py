"""Looking up the surface of plan routes: which days wait, their route, matching and storing.

The route is cut into equal pieces; PostGIS finds the nearest OpenStreetMap way to the middle
of each piece. A route that changed while its roads were fetched (a split or join) is not
stored: the day stays 'pending' and is looked up again.
"""

import json
from dataclasses import dataclass

from sqlalchemy import case, delete, func, select, text, update
from sqlalchemy.orm import Session

from move.db.models import PlanDay, PlanDaySurface
from move.db.queries.plan_days import horizontal_length_m
from move.planning.surfaces import SurfaceStretch

PENDING, DONE, FAILED = "pending", "done", "failed"
MAX_PRIVATE_SHARE = 0.25  # of a short route, at most this much is held back at each end
# The roads of one lookup, with a spatial index: each piece of the route asks for its nearest.
CREATE_WAYS = (
    text("DROP TABLE IF EXISTS surface_ways"),
    text("CREATE TEMPORARY TABLE surface_ways (way_index integer, line geometry) ON COMMIT DROP"),
)
INSERT_WAYS = text("""
    INSERT INTO surface_ways
    SELECT (way ->> 'index')::int, ST_SetSRID(ST_GeomFromGeoJSON(way ->> 'line'), 4326)
    FROM jsonb_array_elements(CAST(:ways AS jsonb)) AS way
""")
INDEX_WAYS = (
    text("CREATE INDEX ON surface_ways USING gist (line)"),
    text("ANALYZE surface_ways"),
)
# Per piece: the nearest ways by the index (flat degrees), then the nearest of those in metres.
NEAREST_WAYS = text("""
WITH route AS MATERIALIZED (
    SELECT ST_Force2D(route) AS line FROM plan_days WHERE id = :day_id
),
pieces AS (
    SELECT piece,
           ST_LineInterpolatePoint(line, (piece + 0.5) / CAST(:pieces AS float8)) AS point
    FROM route, generate_series(0, :pieces - 1) AS piece
)
SELECT nearest.way_index
FROM pieces
LEFT JOIN LATERAL (
    SELECT candidate.way_index, candidate.distance_m
    FROM (
        SELECT way_index, ST_Distance(line::geography, pieces.point::geography) AS distance_m
        FROM surface_ways
        ORDER BY line <-> pieces.point
        LIMIT :candidates
    ) AS candidate
    ORDER BY candidate.distance_m
    LIMIT 1
) AS nearest ON nearest.distance_m <= :max_m
ORDER BY pieces.piece
""")


@dataclass(frozen=True)
class RouteForLookup:
    """A simplified route to ask Overpass about, its length, and a hash of the exact route."""

    coordinates: list[tuple[float, float]]
    length_m: float
    route_hash: str


def route_hash(route: object) -> object:
    """A hash of the route as stored: it changes when the day is split or joined."""
    return func.md5(func.ST_AsEWKB(route))


def pending_day_ids(session: Session, limit: int) -> list[int]:
    """Days whose surface is still to be looked up, oldest first."""
    query = select(PlanDay.id).where(PlanDay.surface_status == PENDING).order_by(PlanDay.id)
    return list(session.scalars(query.limit(limit)))


def route_for_lookup(
    session: Session, day_id: int, tolerance_deg: float, private_end_m: float
) -> RouteForLookup | None:
    """The day's route without its first and last private_end_m, simplified; None if gone."""
    length_m = horizontal_length_m(PlanDay.route)
    end_share = func.coalesce(
        func.least(private_end_m / func.nullif(length_m, 0), MAX_PRIVATE_SHARE), 0
    )
    middle = func.ST_LineSubstring(func.ST_Force2D(PlanDay.route), end_share, 1 - end_share)
    flat = func.ST_Simplify(middle, tolerance_deg)
    query = select(func.ST_AsGeoJSON(flat), length_m, route_hash(PlanDay.route))
    row = session.execute(query.where(PlanDay.id == day_id)).one_or_none()
    if row is None:
        return None
    coordinates = [(lon, lat) for lon, lat in json.loads(row[0])["coordinates"]]
    return RouteForLookup(coordinates, row[1], row[2])


@dataclass(frozen=True)
class MatchLimits:
    """How far a way may lie from the middle of a piece, and how many near ways are measured."""

    max_m: float
    candidates: int


def nearest_ways(
    session: Session,
    day_id: int,
    pieces: int,
    lines: list[list[tuple[float, float]]],
    limits: MatchLimits,
) -> list[int | None]:
    """Per piece of the route: the index in lines of the nearest way, None if none is close."""
    ways = [
        {"index": index, "line": json.dumps({"type": "LineString", "coordinates": line})}
        for index, line in enumerate(lines)
    ]
    for statement in CREATE_WAYS:
        session.execute(statement)
    session.execute(INSERT_WAYS, {"ways": json.dumps(ways)})
    for statement in INDEX_WAYS:
        session.execute(statement)
    values = {"pieces": pieces, "day_id": day_id}
    values |= {"max_m": limits.max_m, "candidates": limits.candidates}
    return list(session.scalars(NEAREST_WAYS, values))


def lock_unchanged_day(session: Session, day_id: int, expected_hash: str) -> PlanDay | None:
    """The day, locked, if its route is still the one that was looked up."""
    query = select(PlanDay).where(PlanDay.id == day_id, route_hash(PlanDay.route) == expected_hash)
    return session.scalar(query.with_for_update())


def store_stretches(
    session: Session, day_id: int, expected_hash: str, stretches: list[SurfaceStretch]
) -> bool:
    """Replace the day's surface by these stretches; False if the route changed meanwhile."""
    day = lock_unchanged_day(session, day_id, expected_hash)
    if day is None:
        return False
    session.execute(delete(PlanDaySurface).where(PlanDaySurface.day_id == day_id))
    session.add_all(PlanDaySurface(day_id=day_id, **vars(stretch)) for stretch in stretches)
    day.surface_status, day.surface_attempts = DONE, 0
    return True


def record_failure(session: Session, day_id: int, max_attempts: int) -> None:
    """One more failed look-up; after max_attempts the day is given up ('failed')."""
    attempts = PlanDay.surface_attempts + 1
    status = case((attempts >= max_attempts, FAILED), else_=PlanDay.surface_status)
    statement = update(PlanDay).where(PlanDay.id == day_id)
    session.execute(statement.values(surface_attempts=attempts, surface_status=status))


def request_lookup(session: Session, day_id: int) -> None:
    """Look the day's surface up again, with a fresh count of attempts."""
    statement = update(PlanDay).where(PlanDay.id == day_id)
    session.execute(statement.values(surface_status=PENDING, surface_attempts=0))
