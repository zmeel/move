"""Bringing a route back from the archive of a plan: as an alternative of a day (owned by who
brings it back, so it never replaces a route by itself), or as a new last day of the plan with
the notes it had. Either way it leaves the archive. Nothing here commits.
"""

from sqlalchemy.orm import Session

from move.db.models import PlanArchivedRoute, PlanDay, PlanDayAlternative
from move.db.queries.plan_days import next_position
from move.planning.legs import legs_from_json
from move.planning.route_archive import climbing_fields
from move.planning.route_draft import WorkingRoute, surfaces_from_json
from move.planning.route_saving import apply_route

FROM_ARCHIVE = "Uit het archief"  # the source file of a day made from the archive


def restore_as_alternative(
    session: Session, archived: PlanArchivedRoute, day: PlanDay, owner_id: int | None
) -> PlanDayAlternative:
    """The archived route as a new alternative of the day; it leaves the archive."""
    alternative = PlanDayAlternative(
        day_id=day.id, name=archived.name, owner_user_id=owner_id,
        surfaces=archived.surfaces, legs=archived.legs, **climbing_fields(archived),
    )  # fmt: skip
    session.add(alternative)
    session.delete(archived)
    session.flush()
    return alternative


def restore_as_day(session: Session, archived: PlanArchivedRoute, owner_id: int | None) -> PlanDay:
    """The archived route as the last day of the plan, with its notes; it leaves the archive."""
    plan_id = archived.plan_id
    day = PlanDay(plan_id=plan_id, position=next_position(session, plan_id), name=archived.name)
    day.source_file, day.route_owner_id, day.notes = FROM_ARCHIVE, owner_id, archived.notes
    day.route, day.has_elevation = archived.route, archived.has_elevation
    session.add(day)
    session.flush()
    surfaces, legs = surfaces_from_json(archived.surfaces), legs_from_json(archived.legs)
    apply_route(session, day, WorkingRoute(archived.route, surfaces, legs))
    session.delete(archived)
    session.flush()
    return day
