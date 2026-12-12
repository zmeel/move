"""The legs of a day when it is split or joined: they move along with the route, as its
surface does (plan_surface_edits.py). The line drawn between two joined routes that did not
meet is a straight leg.
"""

from sqlalchemy.orm import Session

from move.db.models.plan_legs import STRAIGHT
from move.db.queries.plan_surface_edits import GAP_MIN_FRACTION, flat_lengths
from move.db.queries.route_versions import day_legs, replace_legs
from move.planning.legs import WHOLE_ROUTE, RouteLeg, closed_legs, kept_legs
from move.planning.reroute_surface import Section, moved_part


def split_legs(session: Session, first_id: int, second_id: int, fraction: float) -> None:
    """Give both parts of a day split at the fraction their part of its legs."""
    legs = day_legs(session, first_id)
    replace_legs(session, second_id, kept_legs(legs, Section(fraction, 1.0)))
    replace_legs(session, first_id, kept_legs(legs, Section(0.0, fraction)))


def moved_legs(legs: list[RouteLeg], onto: Section) -> list[RouteLeg]:
    """The legs of a whole route placed onto a section of a longer one."""
    moved = [moved_part(leg, WHOLE_ROUTE, onto) for leg in legs]
    return [leg for leg in moved if leg is not None]


def join_legs(session: Session, first_id: int, second_id: int, lengths: tuple) -> None:
    """After the first day got the joined route: the legs of both days on it, a straight leg
    between them where the routes did not meet. lengths: flat lengths before the join."""
    first_length, second_length = lengths
    total = flat_lengths(session, first_id)[first_id] or 1.0
    first_end, second_start = first_length / total, (total - second_length) / total
    gap = [RouteLeg(first_end, second_start, STRAIGHT)]
    legs = [
        *moved_legs(day_legs(session, first_id), Section(0.0, first_end)),
        *(gap if second_start - first_end > GAP_MIN_FRACTION else []),
        *moved_legs(day_legs(session, second_id), Section(second_start, 1.0)),
    ]
    replace_legs(session, first_id, closed_legs(legs))
