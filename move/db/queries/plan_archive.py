"""The archive of a plan (plan_archive.py in models): its routes as the archive page lists them
and draws them, one archived route, its points for a GPX file, and how many there are.
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from move.db.models import PlanArchivedRoute, PlanDay, User
from move.db.queries.plan_days import horizontal_length_m
from move.planning.gpx import GpxPoint

ARCHIVE_POINTS = text("""
SELECT ST_Y(dump.geom), ST_X(dump.geom), ST_Z(dump.geom)
FROM plan_archived_routes AS archived, ST_DumpPoints(archived.route) AS dump
WHERE archived.id = :archived_id
ORDER BY dump.path
""")


@dataclass(frozen=True)
class ArchiveRow:
    """An archived route as the archive page lists it."""

    id: int
    name: str
    reason: str
    owner_user_id: int | None
    owner_name: str | None  # None: the admin
    archived_by: str
    distance_m: float
    ascent_m: float | None
    archived_at: datetime
    source_day_id: int | None
    source_day_name: str | None  # None once that day is gone
    has_notes: bool


def archive_rows(session: Session, plan_id: int) -> list[ArchiveRow]:
    """The plan's archived routes, newest first."""
    archived = PlanArchivedRoute
    query = (
        select(
            archived.id, archived.name, archived.reason, archived.owner_user_id, User.username,
            archived.archived_by, horizontal_length_m(archived.route), archived.ascent_m,
            archived.archived_at, archived.source_day_id, PlanDay.name,
            archived.notes.regexp_match(r"\S"),
        )
        .outerjoin(User, User.id == archived.owner_user_id)
        .outerjoin(PlanDay, PlanDay.id == archived.source_day_id)
        .where(archived.plan_id == plan_id)
        .order_by(archived.archived_at.desc(), archived.id.desc())
    )  # fmt: skip
    return [ArchiveRow(*row) for row in session.execute(query)]


def archive_lines(session: Session, plan_id: int, tolerance_deg: float) -> list[tuple[int, str]]:
    """(id, GeoJSON of the simplified route) per archived route of the plan."""
    simplified = func.ST_SimplifyPreserveTopology(PlanArchivedRoute.route, tolerance_deg)
    query = select(PlanArchivedRoute.id, func.ST_AsGeoJSON(simplified))
    query = query.where(PlanArchivedRoute.plan_id == plan_id)
    return [tuple(row) for row in session.execute(query.order_by(PlanArchivedRoute.id))]


def archived_route(session: Session, plan_id: int, archived_id: int) -> PlanArchivedRoute | None:
    """An archived route of this plan, or None."""
    query = select(PlanArchivedRoute).where(
        PlanArchivedRoute.plan_id == plan_id, PlanArchivedRoute.id == archived_id
    )
    return session.scalar(query)


def count_archived(session: Session, plan_id: int) -> int:
    """How many routes the archive of the plan holds."""
    query = select(func.count()).where(PlanArchivedRoute.plan_id == plan_id)
    return session.scalar(query)


def archived_points(session: Session, archived: PlanArchivedRoute) -> list[GpxPoint]:
    """The points of the archived route in order; elevations only if they are real."""
    rows = session.execute(ARCHIVE_POINTS, {"archived_id": archived.id})
    return [GpxPoint(lat, lon, elevation if archived.has_elevation else None)
            for lat, lon, elevation in rows]  # fmt: skip
