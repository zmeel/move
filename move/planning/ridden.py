"""Which workouts rode a day of a plan: decided from how much of each overlaps the route.

PostGIS measures, per day and workout, the part of the workout within RIDDEN_BUFFER_M of the
day's route. A workout counts when most of it follows the route (so a ride that only crosses
it or shares a short stretch does not) and it covers a fair share of the day (so a short
local ride on a bit of the route does not). A day ridden in two recordings still counts.
"""

from collections.abc import Iterable
from dataclasses import dataclass

RIDDEN_BUFFER_M = 50.0  # GPS error plus planned routes drawn beside the road
MIN_WORKOUT_SHARE = 0.5  # at least half of the workout lies on the day's route
MIN_DAY_SHARE = 0.1  # and it covers at least a tenth of the day
FULLY_RIDDEN_SHARE = 0.8  # from here on a day counts as ridden, below as partly ridden


@dataclass(frozen=True)
class RouteOverlap:
    """A workout near a day's route: the lengths of both and of the workout on the route."""

    day_id: int
    day_m: float
    workout_id: int
    workout_m: float
    on_route_m: float


def is_ridden(overlap: RouteOverlap) -> bool:
    """Most of the workout follows the day's route and it covers a fair part of the day."""
    if overlap.workout_m <= 0 or overlap.day_m <= 0:
        return False
    follows_route = overlap.on_route_m / overlap.workout_m >= MIN_WORKOUT_SHARE
    return follows_route and overlap.on_route_m / overlap.day_m >= MIN_DAY_SHARE


def day_coverage(overlaps: Iterable[RouteOverlap]) -> dict[int, float]:
    """The share of each day covered by the workouts that rode it (at most 1)."""
    covered_m: dict[int, float] = {}
    day_lengths_m: dict[int, float] = {}
    for overlap in overlaps:
        covered_m[overlap.day_id] = covered_m.get(overlap.day_id, 0.0) + overlap.on_route_m
        day_lengths_m[overlap.day_id] = overlap.day_m
    return {day_id: min(1.0, covered_m[day_id] / day_lengths_m[day_id]) for day_id in covered_m}
