"""The versions of a plan day's route (plan_route_versions.py) and the stored surface of a day,
as the route editor reads and changes them.
"""

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from move.db.models import PlanDayLeg, PlanDaySurface, PlanRouteVersion
from move.db.models.plan_route_versions import SAVED
from move.planning.legs import RouteLeg, closed_legs, imported_legs
from move.planning.surfaces import SurfaceStretch


def day_versions(session: Session, day_id: int) -> list[PlanRouteVersion]:
    """Every version of the day's route, oldest first."""
    query = select(PlanRouteVersion).where(PlanRouteVersion.day_id == day_id)
    return list(session.scalars(query.order_by(PlanRouteVersion.id)))


def delete_kinds(session: Session, day_id: int, *kinds: str) -> None:
    """Remove the day's versions of these kinds."""
    version = PlanRouteVersion
    session.execute(delete(version).where(version.day_id == day_id, version.kind.in_(kinds)))


def forget_versions(session: Session, *day_ids: int) -> None:
    """Remove every version of these days: after a split or join they no longer fit."""
    session.execute(delete(PlanRouteVersion).where(PlanRouteVersion.day_id.in_(day_ids)))


def keep_newest_saved(session: Session, day_id: int, count: int) -> None:
    """Remove the day's oldest saved versions, so that at most count are left."""
    version = PlanRouteVersion
    newest = (
        select(version.id)
        .where(version.day_id == day_id, version.kind == SAVED)
        .order_by(version.id.desc())
        .limit(count)
    )
    old = (version.day_id == day_id) & (version.kind == SAVED) & version.id.not_in(newest)
    session.execute(delete(version).where(old))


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
