"""Combine the values of several workouts into one value, e.g. per week (the Verkennen tab).

Totals (distance, TRIMP) are summed; averages that hold for the time of a workout (heart rate,
speed, power) are weighted by duration, so a long workout weighs more than a short one; peaks
take the highest value; other values (PTE, VO2max) take the plain mean.
"""

from collections.abc import Sequence
from dataclasses import dataclass

SUM = "sum"
MEAN = "mean"
TIME_WEIGHTED_MEAN = "time_weighted_mean"
MAXIMUM = "max"
METHODS = (SUM, MEAN, TIME_WEIGHTED_MEAN, MAXIMUM)


@dataclass(frozen=True)
class WeightedValue:
    """The value of one workout and its duration, the weight of a time-weighted mean."""

    value: float
    duration_s: float


def mean(values: Sequence[float]) -> float:
    """Arithmetic mean: sum(x) / n."""
    return sum(values) / len(values)


def time_weighted_mean(values: Sequence[WeightedValue]) -> float:
    """Weighted mean: sum(x * t) / sum(t); the plain mean when no workout has a duration."""
    total_s = sum(item.duration_s for item in values)
    if total_s <= 0:
        return mean([item.value for item in values])
    return sum(item.value * item.duration_s for item in values) / total_s


def aggregate(values: Sequence[WeightedValue], method: str) -> float | None:
    """One value for the workouts: sum, mean, time-weighted mean or maximum; None when empty."""
    if not values:
        return None
    plain = [item.value for item in values]
    if method == SUM:
        return sum(plain)
    if method == MAXIMUM:
        return max(plain)
    if method == TIME_WEIGHTED_MEAN:
        return time_weighted_mean(values)
    return mean(plain)
