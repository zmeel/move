"""Putting routes in the archive of a plan (plan_archive.py in models) instead of losing them:
the route of a day before an alternative replaces it, before a split or join, or when the day is
deleted; and an alternative that is taken away. Nothing here commits.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from move.db.models import PlanArchivedRoute, PlanDay, PlanDayAlternative
from move.db.models.plan_archive import DELETED
from move.db.queries.plan_alternatives import day_alternatives
from move.planning.legs import legs_json
from move.planning.route_draft import WorkingRoute, alternative_route, day_route, surfaces_json

USERNAME_LENGTH = 50  # as archived_by


def climbing_fields(holder: PlanDay | PlanDayAlternative | PlanArchivedRoute) -> dict:
    """The route of a day, alternative or archived route with its elevations and climbing."""
    return {
        "route": holder.route, "has_elevation": holder.has_elevation,
        "ascent_m": holder.ascent_m, "descent_m": holder.descent_m,
    }  # fmt: skip


@dataclass(frozen=True)
class Archiving:
    """Why a route goes to the archive (plan_archive.py) and who put it there."""

    reason: str
    archived_by: str


def archived(
    day: PlanDay, archiving: Archiving, source: PlanDay | PlanDayAlternative, working: WorkingRoute
) -> PlanArchivedRoute:
    """An archive row with the route of the day or alternative (source) as it is now."""
    return PlanArchivedRoute(
        plan_id=day.plan_id, source_day_id=day.id, reason=archiving.reason,
        archived_by=archiving.archived_by[:USERNAME_LENGTH], name=source.name,
        surfaces=surfaces_json(working.surfaces), legs=legs_json(working.legs),
        **climbing_fields(source),
    )  # fmt: skip


def archive_day_route(session: Session, day: PlanDay, archiving: Archiving) -> PlanArchivedRoute:
    """Keep the day's own route, surface and legs in the archive; with its notes if deleted."""
    row = archived(day, archiving, day, day_route(session, day))
    row.owner_user_id = day.route_owner_id
    row.notes = day.notes if archiving.reason == DELETED else ""
    session.add(row)
    return row


def archive_alternative(
    session: Session, day: PlanDay, alternative: PlanDayAlternative, archiving: Archiving
) -> PlanArchivedRoute:
    """Keep an alternative of the day in the archive (it is not deleted here)."""
    row = archived(day, archiving, alternative, alternative_route(alternative))
    row.owner_user_id = alternative.owner_user_id
    session.add(row)
    return row


def archive_alternatives(session: Session, day: PlanDay, archiving: Archiving) -> None:
    """Move every alternative of the day to the archive: they no longer fit the day."""
    for alternative in day_alternatives(session, day.id):
        archive_alternative(session, day, alternative, archiving)
        session.delete(alternative)
    session.flush()


def archive_whole_day(session: Session, day: PlanDay, archiving: Archiving) -> None:
    """The day's route and all its alternatives to the archive, before the day changes."""
    archive_day_route(session, day, archiving)
    archive_alternatives(session, day, archiving)
