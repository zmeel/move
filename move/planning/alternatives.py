"""Alternatives of a day's route: a copy someone makes to change on their own (the day's route
is changed only by its owner), choosing one as the route of the day, and taking one away. A
route that is replaced or taken away goes to the archive of the plan (route_archive.py).
"""

from sqlalchemy.orm import Session

from move.db.models import PlanArchivedRoute, PlanDay, PlanDayAlternative
from move.db.models.plan_alternatives import MAX_ROUTE_NAME_LENGTH
from move.db.models.plan_archive import REMOVED, REPLACED
from move.db.models.plan_route_versions import DRAFT, UNDONE
from move.db.queries import route_versions as versions
from move.db.queries.plan_day_edits import lock_day
from move.planning.legs import legs_json
from move.planning.route_archive import (
    Archiving,
    archive_alternative,
    archive_day_route,
    climbing_fields,
)
from move.planning.route_draft import alternative_route, own_route, surfaces_json
from move.planning.route_saving import apply_route
from move.planning.route_subject import RouteSubject


def copy_name(name: str, username: str) -> str:
    """The name of a copy: whose it is, then the route it came from."""
    return f"{username}: {name}"[:MAX_ROUTE_NAME_LENGTH]


def copy_route(
    session: Session, subject: RouteSubject, owner_id: int | None, username: str
) -> PlanDayAlternative:
    """A new alternative of the day: the route as saved (not a concept), owned by the copier."""
    source = subject.alternative or subject.day
    working = own_route(session, subject)
    alternative = PlanDayAlternative(
        day_id=subject.day.id, name=copy_name(source.name, username), owner_user_id=owner_id,
        surfaces=surfaces_json(working.surfaces), legs=legs_json(working.legs),
        **climbing_fields(source),
    )  # fmt: skip
    session.add(alternative)
    session.flush()
    return alternative


def choose_alternative(
    session: Session, day: PlanDay, alternative: PlanDayAlternative, chosen_by: str
) -> None:
    """The alternative becomes the route of the day (and its owner the route's owner); the
    day's route goes to the archive and an open concept on it is thrown away."""
    lock_day(session, day)
    archive_day_route(session, day, Archiving(REPLACED, chosen_by))
    versions.delete_kinds(session, day.id, (DRAFT, UNDONE))
    day.has_elevation = alternative.has_elevation
    apply_route(session, day, alternative_route(alternative))
    day.route_owner_id = alternative.owner_user_id
    session.delete(alternative)
    session.flush()


def remove_alternative(
    session: Session, day: PlanDay, alternative: PlanDayAlternative, removed_by: str
) -> PlanArchivedRoute:
    """Take the alternative away; it is kept in the archive of the plan."""
    lock_day(session, day)
    row = archive_alternative(session, day, alternative, Archiving(REMOVED, removed_by))
    session.delete(alternative)
    session.flush()
    return row
