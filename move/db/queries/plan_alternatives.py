"""The alternatives of a plan day's route: finding them, copying the day's route into a new one,
and their lengths for the page of the day (plan_alternatives.py in models).
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from move.db.models import PlanDay, PlanDayAlternative, User
from move.db.queries.plan_days import horizontal_length_m


@dataclass(frozen=True)
class AlternativeRow:
    """An alternative as the page of a day lists it."""

    id: int
    name: str
    owner_user_id: int | None
    owner_name: str | None  # None: the admin
    distance_m: float
    ascent_m: float | None
    created_at: datetime


def day_alternative(
    session: Session, day_id: int, alternative_id: int
) -> PlanDayAlternative | None:
    """An alternative of this day, or None."""
    query = select(PlanDayAlternative).where(
        PlanDayAlternative.day_id == day_id, PlanDayAlternative.id == alternative_id
    )
    return session.scalar(query)


def alternative_rows(session: Session, day_id: int) -> list[AlternativeRow]:
    """The day's alternatives, oldest first, with their length and who made them."""
    alternative = PlanDayAlternative
    query = (
        select(
            alternative.id, alternative.name, alternative.owner_user_id, User.username,
            horizontal_length_m(alternative.route), alternative.ascent_m, alternative.created_at,
        )
        .outerjoin(User, User.id == alternative.owner_user_id)
        .where(alternative.day_id == day_id)
        .order_by(alternative.id)
    )  # fmt: skip
    return [AlternativeRow(*row) for row in session.execute(query)]


def count_alternatives(session: Session, day_id: int) -> int:
    """How many alternatives the day has."""
    query = select(func.count()).where(PlanDayAlternative.day_id == day_id)
    return session.scalar(query)


def day_alternatives(session: Session, day_id: int) -> list[PlanDayAlternative]:
    """The day's alternatives, oldest first."""
    query = select(PlanDayAlternative).where(PlanDayAlternative.day_id == day_id)
    return list(session.scalars(query.order_by(PlanDayAlternative.id)))


def alternative_names(session: Session, day_id: int) -> set[str]:
    """The names of the day's alternatives, to give a copy a name of its own."""
    query = select(PlanDayAlternative.name).where(PlanDayAlternative.day_id == day_id)
    return set(session.scalars(query))


def copy_of_day(day: PlanDay, name: str, owner_id: int | None) -> PlanDayAlternative:
    """A new alternative with the day's route and climbing (surface and legs: see the caller)."""
    return PlanDayAlternative(
        day_id=day.id, name=name, owner_user_id=owner_id, route=day.route,
        has_elevation=day.has_elevation, ascent_m=day.ascent_m, descent_m=day.descent_m,
    )  # fmt: skip


def alternative_lines(
    session: Session, day_id: int, tolerance_deg: float
) -> list[tuple[int, str, str | None, str]]:
    """(id, name, owner's username or None for the admin, GeoJSON of the simplified route) per
    alternative of the day, oldest first."""
    alternative = PlanDayAlternative
    simplified = func.ST_SimplifyPreserveTopology(alternative.route, tolerance_deg)
    query = (
        select(alternative.id, alternative.name, User.username, func.ST_AsGeoJSON(simplified))
        .outerjoin(User, User.id == alternative.owner_user_id)
        .where(alternative.day_id == day_id)
        .order_by(alternative.id)
    )
    return [tuple(row) for row in session.execute(query)]
