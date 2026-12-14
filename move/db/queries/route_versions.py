"""The versions of a plan day's route (plan_route_versions.py) and the stored surface of a day,
as the route editor reads and changes them.
"""

from sqlalchemy import ColumnElement, delete, select
from sqlalchemy.orm import Session

from move.db.models import PlanDayLeg, PlanDaySurface, PlanRouteVersion
from move.db.models.plan_route_versions import SAVED
from move.planning.legs import RouteLeg, closed_legs, imported_legs
from move.planning.surfaces import SurfaceStretch


def of_route(day_id: int, alternative_id: int | None) -> ColumnElement[bool]:
    """The versions of a day's own route (alternative_id None), or of one of its alternatives."""
    version = PlanRouteVersion
    if alternative_id is None:
        return (version.day_id == day_id) & version.alternative_id.is_(None)
    return (version.day_id == day_id) & (version.alternative_id == alternative_id)


def day_versions(
    session: Session, day_id: int, alternative_id: int | None = None
) -> list[PlanRouteVersion]:
    """Every version of the day's route (or of its alternative), oldest first."""
    query = select(PlanRouteVersion).where(of_route(day_id, alternative_id))
    return list(session.scalars(query.order_by(PlanRouteVersion.id)))


def delete_kinds(
    session: Session, day_id: int, kinds: tuple[str, ...], alternative_id: int | None = None
) -> None:
    """Remove the versions of these kinds of the day's route (or of its alternative)."""
    wanted = of_route(day_id, alternative_id) & PlanRouteVersion.kind.in_(kinds)
    session.execute(delete(PlanRouteVersion).where(wanted))


def forget_versions(session: Session, *day_ids: int) -> None:
    """Remove every version of these days' own routes: after a split or join they no longer
    fit."""
    version = PlanRouteVersion
    own = version.day_id.in_(day_ids) & version.alternative_id.is_(None)
    session.execute(delete(version).where(own))


def keep_newest_saved(
    session: Session, day_id: int, count: int, alternative_id: int | None = None
) -> None:
    """Remove the oldest saved versions of the route, so that at most count are left."""
    version = PlanRouteVersion
    saved = of_route(day_id, alternative_id) & (version.kind == SAVED)
    newest = select(version.id).where(saved).order_by(version.id.desc()).limit(count)
    session.execute(delete(version).where(saved & version.id.not_in(newest)))


def day_stretches(session: Session, day_id: int) -> list[SurfaceStretch]:
    """The stored surface of the day, in order."""
    stretch = PlanDaySurface
    query = select(stretch).where(stretch.day_id == day_id).order_by(stretch.start_fraction)
    return [
        SurfaceStretch(row.start_fraction, row.end_fraction, row.surface, row.osm_surface)
        for row in session.scalars(query)
    ]


def replace_stretches(session: Session, day_id: int, stretches: list[SurfaceStretch]) -> None:
    """Store these stretches as the day's surface, instead of the ones it had."""
    session.execute(delete(PlanDaySurface).where(PlanDaySurface.day_id == day_id))
    session.add_all(PlanDaySurface(day_id=day_id, **vars(stretch)) for stretch in stretches)


def day_legs(session: Session, day_id: int) -> list[RouteLeg]:
    """The stored legs of the day, in order; one fixed leg if it has none."""
    query = (
        select(PlanDayLeg).where(PlanDayLeg.day_id == day_id).order_by(PlanDayLeg.start_fraction)
    )
    legs = [RouteLeg(row.start_fraction, row.end_fraction, row.kind, row.profile)
            for row in session.scalars(query)]  # fmt: skip
    return closed_legs(legs) if legs else imported_legs()


def replace_legs(session: Session, day_id: int, legs: list[RouteLeg]) -> None:
    """Store these legs as the day's, instead of the ones it had; none for one fixed leg."""
    session.execute(delete(PlanDayLeg).where(PlanDayLeg.day_id == day_id))
    if legs != imported_legs():
        session.add_all(PlanDayLeg(day_id=day_id, **vars(leg)) for leg in legs)
