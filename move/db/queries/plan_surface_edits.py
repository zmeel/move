"""The surface of a day when it is split or joined: its stretches move along, nothing is fetched.

Stretches are fractions of the route as PostGIS measures it (ST_LineSubstring, flat), the same
measure a split uses, so a split at fraction f maps [0, f] and [f, 1] each onto [0, 1].
"""

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.orm import Session

from move.db.models import PlanDay, PlanDaySurface
from move.db.queries.plan_surfaces import DONE, PENDING

STRETCH_COLUMNS = ("day_id", "start_fraction", "end_fraction", "surface", "osm_surface")


def copy_second_part(session: Session, first_id: int, second_id: int, fraction: float) -> None:
    """The stretches after the split, rescaled from [fraction, 1] to [0, 1], for the new day."""
    rest = 1.0 - fraction
    stretch = PlanDaySurface
    query = select(
        func.cast(second_id, stretch.day_id.type),
        (func.greatest(stretch.start_fraction, fraction) - fraction) / rest,
        (stretch.end_fraction - fraction) / rest,
        stretch.surface,
        stretch.osm_surface,
    ).where(stretch.day_id == first_id, stretch.end_fraction > fraction)
    session.execute(insert(stretch).from_select(STRETCH_COLUMNS, query))


def keep_first_part(session: Session, first_id: int, fraction: float) -> None:
    """The stretches before the split, rescaled from [0, fraction] to [0, 1]."""
    stretch = PlanDaySurface
    mine = stretch.day_id == first_id
    session.execute(delete(stretch).where(mine, stretch.start_fraction >= fraction))
    end = func.least(stretch.end_fraction, fraction) / fraction
    rescaled = {"start_fraction": stretch.start_fraction / fraction, "end_fraction": end}
    session.execute(update(stretch).where(mine).values(rescaled))


def split_surfaces(session: Session, first: PlanDay, second: PlanDay, fraction: float) -> None:
    """Give both parts of a split day their part of its surface (if it was looked up)."""
    session.flush()
    if first.surface_status != DONE:
        return
    copy_second_part(session, first.id, second.id, fraction)
    keep_first_part(session, first.id, fraction)
    second.surface_status = DONE


def first_share(session: Session, first_id: int, second_id: int) -> float:
    """The first route's part of the two routes together, in the flat measure of fractions."""
    length_deg = func.ST_Length(func.ST_Force2D(PlanDay.route))
    query = select(PlanDay.id, length_deg).where(PlanDay.id.in_((first_id, second_id)))
    lengths = {day_id: length_deg for day_id, length_deg in session.execute(query)}
    total = lengths[first_id] + lengths[second_id]
    return lengths[first_id] / total if total else 1.0


def join_surfaces(session: Session, first: PlanDay, second: PlanDay) -> None:
    """Before the routes are joined: the stretches of both, on the joined route.

    If one of them was not looked up yet, the joined day is looked up again as a whole.
    """
    stretch = PlanDaySurface
    if first.surface_status != DONE or second.surface_status != DONE:
        session.execute(delete(stretch).where(stretch.day_id.in_((first.id, second.id))))
        first.surface_status, first.surface_attempts = PENDING, 0
        return
    share = first_share(session, first.id, second.id)
    on_first = {
        "start_fraction": stretch.start_fraction * share,
        "end_fraction": stretch.end_fraction * share,
    }
    on_second = {"day_id": first.id,
                 "start_fraction": share + stretch.start_fraction * (1 - share),
                 "end_fraction": share + stretch.end_fraction * (1 - share)}  # fmt: skip
    session.execute(update(stretch).where(stretch.day_id == first.id).values(on_first))
    session.execute(update(stretch).where(stretch.day_id == second.id).values(on_second))
