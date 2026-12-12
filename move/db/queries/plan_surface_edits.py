"""The surface of a day when it is split or joined: its stretches move along, nothing is fetched.

Stretches are fractions of the route as PostGIS measures it (ST_LineSubstring, flat), the same
measure a split uses, so a split at fraction f maps [0, f] and [f, 1] each onto [0, 1].
"""

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.orm import Session

from move.db.models import PlanDay, PlanDaySurface
from move.db.queries.plan_surfaces import DONE, PENDING
from move.planning.surfaces import UNKNOWN_CLASS

GAP_MIN_FRACTION = 1e-6  # routes that meet leave no gap, only rounding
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
    """Give both parts of a split day their part of its stretches, and its status.

    Stretches always fit the current route (every change of a route moves them along), so
    they are split whatever the status; a lookup that is still to come replaces them.
    """
    session.flush()
    copy_second_part(session, first.id, second.id, fraction)
    keep_first_part(session, first.id, fraction)
    second.surface_status = first.surface_status
    second.surface_attempts = first.surface_attempts


def flat_lengths(session: Session, *day_ids: int) -> dict[int, float]:
    """The flat length of each day's route, the measure of fractions (ST_LineSubstring)."""
    length = func.ST_Length(func.ST_Force2D(PlanDay.route))
    query = select(PlanDay.id, length).where(PlanDay.id.in_(day_ids))
    return {day_id: length for day_id, length in session.execute(query)}


def add_gap(session: Session, day_id: int, start: float, end: float) -> None:
    """The line drawn between two joined routes that did not meet: its surface is unknown."""
    if end - start > GAP_MIN_FRACTION:
        session.add(PlanDaySurface(
            day_id=day_id, start_fraction=start, end_fraction=end, surface=UNKNOWN_CLASS
        ))  # fmt: skip


def move_onto_joined(session: Session, first: PlanDay, second: PlanDay, lengths: tuple) -> None:
    """Both days' stretches as fractions of the joined route: first, a gap, then second."""
    first_length, second_length = lengths
    total = flat_lengths(session, first.id)[first.id] or 1.0
    first_end, second_start = first_length / total, (total - second_length) / total
    stretch, second_share = PlanDaySurface, 1 - second_start
    on_first = {"start_fraction": stretch.start_fraction * first_end,
                "end_fraction": stretch.end_fraction * first_end}  # fmt: skip
    on_second = {"day_id": first.id,
                 "start_fraction": second_start + stretch.start_fraction * second_share,
                 "end_fraction": second_start + stretch.end_fraction * second_share}  # fmt: skip
    session.execute(update(stretch).where(stretch.day_id == first.id).values(on_first))
    session.execute(update(stretch).where(stretch.day_id == second.id).values(on_second))
    add_gap(session, first.id, first_end, second_start)


def join_surfaces(session: Session, first: PlanDay, second: PlanDay, lengths: tuple) -> None:
    """After first got the joined route: the stretches of both days on it.

    lengths: the flat lengths of both routes before the join. If one of the days was not
    looked up yet, the joined day is looked up again as a whole.
    """
    session.flush()
    if first.surface_status != DONE or second.surface_status != DONE:
        stretch = PlanDaySurface
        session.execute(delete(stretch).where(stretch.day_id.in_((first.id, second.id))))
        first.surface_status, first.surface_attempts = PENDING, 0
        return
    move_onto_joined(session, first, second, lengths)
