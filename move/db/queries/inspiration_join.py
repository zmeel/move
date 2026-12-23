"""Routes of a collection that came as separate tracks from one GPX file, joined into one route.

Tracks of one upload have the same file name and the same created_at (the start of the
transaction that added them), so the same file uploaded twice gives two groups.
"""

from dataclasses import dataclass

from sqlalchemy import delete, func, literal, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from move.db.models import InspirationRoute, PlanInspiration
from move.planning.stage_order import Stage, travel_order

MIN_JOINED = 2

STAGES = text("""
SELECT id, name, ST_Y(ST_StartPoint(first)), ST_X(ST_StartPoint(first)),
       ST_Y(ST_EndPoint(last)), ST_X(ST_EndPoint(last))
FROM inspiration_routes,
     LATERAL (SELECT ST_GeometryN(route, 1) AS first,
                     ST_GeometryN(route, ST_NumGeometries(route)) AS last) AS ends
WHERE id = ANY(:ids) ORDER BY id
""")
JOIN_ROUTES = text("""
UPDATE inspiration_routes SET route = joined.route, name = :name, note = '',
       ascent_m = joined.ascent_m, has_elevation = joined.has_elevation,
       source_url = joined.source_url
FROM (
    SELECT (SELECT ST_Collect(part.geom ORDER BY array_position(CAST(:ids AS integer[]), id),
                              part.path[1])
            FROM inspiration_routes, ST_Dump(route) AS part WHERE id = ANY(:ids)) AS route,
           SUM(ascent_m) AS ascent_m, bool_or(has_elevation) AS has_elevation,
           -- a link stays when there is only one
           CASE WHEN COUNT(DISTINCT NULLIF(source_url, '')) = 1 THEN MAX(source_url) ELSE '' END
               AS source_url
    FROM inspiration_routes WHERE id = ANY(:ids)
) AS joined
WHERE id = :kept_id
""")


@dataclass(frozen=True)
class JoinableUpload:
    """Routes from one file that can become one: any of them, the file, and how many."""

    inspiration_id: int
    source_file: str
    route_count: int


def joinable_uploads(session: Session, owner_id: int | None) -> list[JoinableUpload]:
    """The uploads of owner_id with several routes from one file, newest first."""
    route = InspirationRoute
    query = (
        select(func.min(route.id), route.source_file, func.count())
        .where(route.owner_user_id.is_not_distinct_from(owner_id))
        .group_by(route.source_file, route.created_at)
        .having(func.count() >= MIN_JOINED)
        .order_by(route.created_at.desc(), route.source_file)
    )
    return [JoinableUpload(*row) for row in session.execute(query)]


def lock_upload(session: Session, route: InspirationRoute) -> list[int]:
    """The ids of the routes from the same upload and file, locked until the end of the
    transaction, oldest first."""
    query = select(InspirationRoute.id).where(
        InspirationRoute.owner_user_id.is_not_distinct_from(route.owner_user_id),
        InspirationRoute.source_file == route.source_file,
        InspirationRoute.created_at == route.created_at,
    )
    return list(session.scalars(query.order_by(InspirationRoute.id).with_for_update()))


def stages_in_order(session: Session, ids: list[int]) -> list[int]:
    """The ids in the order the routes follow each other."""
    stages = [
        Stage(own_id, name, (start_lat, start_lon), (end_lat, end_lon))
        for own_id, name, start_lat, start_lon, end_lat, end_lon in session.execute(
            STAGES, {"ids": ids}
        )
    ]
    return [stage.key for stage in travel_order(stages)]


def move_plan_links(session: Session, kept_id: int, ids: list[int]) -> None:
    """Every plan that shows one of the routes shows the kept one."""
    link = PlanInspiration
    plans = select(link.plan_id, literal(kept_id)).where(link.inspiration_id.in_(ids)).distinct()
    values = insert(link).from_select(["plan_id", "inspiration_id"], plans)
    session.execute(values.on_conflict_do_nothing())


def join_upload(session: Session, route: InspirationRoute, name: str) -> tuple[int, int]:
    """Join the routes of the same upload and file into the oldest of them, with this name; the
    names and notes are lost. Returns its id and how many there were (1: nothing to join)."""
    ids = lock_upload(session, route)
    kept_id = ids[0]
    if len(ids) < MIN_JOINED:
        return kept_id, len(ids)
    move_plan_links(session, kept_id, ids)
    values = {"ids": stages_in_order(session, ids), "kept_id": kept_id, "name": name}
    session.execute(JOIN_ROUTES, values)
    session.execute(delete(InspirationRoute).where(InspirationRoute.id.in_(ids[1:])))
    return kept_id, len(ids)
