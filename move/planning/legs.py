"""The legs of a route: the parts between its support points (steunpunten), as fractions of
the flat route like the surface (reroute_surface.py).

The legs cover the route from 0 to 1 without gaps. A route without legs of its own is one
fixed leg: as imported. Two fixed legs in a row are one; between other legs lies a support
point, which can be moved when neither leg next to it is fixed.
"""

from dataclasses import dataclass, replace

from move.db.models.plan_legs import FIXED
from move.planning.reroute_surface import (
    MIN_STRETCH_FRACTION,
    Section,
    kept_stretches,
    mirrored_stretches,
    moved_part,
    new_section,
    spliced,
)


@dataclass(frozen=True)
class RouteLeg:
    """A leg between two fractions of the route; profile only for a routed leg."""

    start_fraction: float
    end_fraction: float
    kind: str
    profile: str | None = None


WHOLE_ROUTE = Section(0.0, 1.0)


def imported_legs() -> list[RouteLeg]:
    """The legs of a route as imported: one fixed leg."""
    return [RouteLeg(0.0, 1.0, FIXED)]


def legs_json(legs: list[RouteLeg]) -> list[list]:
    """Legs as stored with a version: [start, end, kind, profile] each."""
    return [[leg.start_fraction, leg.end_fraction, leg.kind, leg.profile] for leg in legs]


def legs_from_json(rows: list | None) -> list[RouteLeg]:
    """The legs stored with a version; one fixed leg if it has none."""
    return imported_legs() if not rows else closed_legs([RouteLeg(*row) for row in rows])


def joins(previous: RouteLeg, leg: RouteLeg) -> bool:
    """Whether two legs in a row are one: both fixed."""
    return previous.kind == FIXED and leg.kind == FIXED


def closed_legs(legs: list[RouteLeg]) -> list[RouteLeg]:
    """The legs without gaps from 0 to 1, fixed legs in a row joined, empty legs left out."""
    kept = [leg for leg in legs if leg.end_fraction - leg.start_fraction > MIN_STRETCH_FRACTION]
    closed: list[RouteLeg] = []
    for leg in kept or imported_legs():
        start = closed[-1].end_fraction if closed else 0.0
        if closed and joins(closed[-1], leg):
            closed[-1] = replace(closed[-1], end_fraction=leg.end_fraction)
        else:
            closed.append(replace(leg, start_fraction=start))
    closed[-1] = replace(closed[-1], end_fraction=1.0)
    return closed


def anchor_fractions(legs: list[RouteLeg]) -> list[float]:
    """The fractions of the support points: the start, between the legs, the end."""
    return [0.0, *[leg.end_fraction for leg in legs]]


def neighbours(legs: list[RouteLeg], index: int) -> list[RouteLeg]:
    """The legs that meet at support point index: one at the start or end, else two."""
    return legs[max(index - 1, 0) : index + 1]


def is_movable(legs: list[RouteLeg], index: int) -> bool:
    """Whether support point index can be moved: no fixed leg meets there."""
    return all(leg.kind != FIXED for leg in neighbours(legs, index))


def leg_section(legs: list[RouteLeg], index: int) -> Section:
    """The stretch of the route that moving support point index changes."""
    around = neighbours(legs, index)
    return Section(around[0].start_fraction, around[-1].end_fraction)


def followed_legs(
    legs: list[RouteLeg], replaced: Section, flat_lengths: tuple[float, float], part_legs: list
) -> list[RouteLeg]:
    """The legs after replaced (old fractions) got a new part with part_legs (fractions of the
    part); the legs around it keep their length, as the surface does (followed_surface)."""
    new_part = new_section(replaced, flat_lengths)
    middle = [moved_part(leg, WHOLE_ROUTE, new_part) for leg in part_legs]
    return closed_legs(spliced(legs, replaced, new_part, middle))


def mirrored_legs(legs: list[RouteLeg]) -> list[RouteLeg]:
    """The legs of the route turned around."""
    return closed_legs(mirrored_stretches(legs))


def kept_legs(legs: list[RouteLeg], kept: Section) -> list[RouteLeg]:
    """The legs of the part kept of a route, whose fractions run 0 to 1 again."""
    return closed_legs(kept_stretches(legs, kept))
