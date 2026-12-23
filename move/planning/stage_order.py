"""In which order the stages of a long route follow each other: as given (the order in the file
or of the files), or by name ('etappe 2' before 'etappe 10'). The order with the shortest jumps
from the end of one stage to the start of the next wins. A stage is never turned around.
"""

import re
from dataclasses import dataclass
from itertools import pairwise

from move.cleaning.gps import haversine_distance_m

DIGITS = re.compile(r"(\d+)")


@dataclass(frozen=True)
class Stage:
    """A stage: how the caller knows it, its name, and where it starts and ends (lat, lon)."""

    key: int
    name: str
    start: tuple[float, float]
    end: tuple[float, float]


def natural_key(name: str) -> list[object]:
    """Sort key that compares numbers by value: 'dag 2' < 'dag 10'."""
    parts = DIGITS.split(name.lower())
    return [int(part) if part.isdecimal() else part for part in parts]


def total_jump_m(stages: list[Stage]) -> float:
    """The distances from the end of each stage to the start of the next, added up."""
    return sum(
        haversine_distance_m(*before.end, *after.start) for before, after in pairwise(stages)
    )


def travel_order(stages: list[Stage]) -> list[Stage]:
    """The stages as given or by name, whichever has the shortest jumps (as given on a tie)."""
    by_name = sorted(stages, key=lambda stage: natural_key(stage.name))
    return min(stages, by_name, key=total_jump_m)
