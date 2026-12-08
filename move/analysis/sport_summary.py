"""Season totals and averages per person and sport: distance, speed, duration, TRIMP and PTE.

Averages are ratios of totals, so a long workout weighs more than a short one: the average
speed is the total distance divided by the total time of the workouts with a distance.
"""

from dataclasses import dataclass

TRIMP_OUTLIER_ABOVE = 200.0  # a spinning class gives about 50-150; above 200 is an outlier


@dataclass(frozen=True)
class SportTotals:
    """Sums over one person's workouts of one sport; distance sums only cover workouts with one."""

    person: str
    sport: str
    workout_count: int
    duration_s: float
    distance_m: float
    distance_workout_count: int
    distance_duration_s: float
    trimp_sum: float
    trimp_count: int
    pte_sum: float
    pte_count: int


def average_distance_m(totals: SportTotals) -> float | None:
    """Mean distance per workout: total distance / workouts with a distance."""
    if not totals.distance_workout_count:
        return None
    return totals.distance_m / totals.distance_workout_count


def average_speed_ms(totals: SportTotals) -> float | None:
    """Time-weighted mean speed: total distance / total duration of those workouts."""
    if not totals.distance_duration_s:
        return None
    return totals.distance_m / totals.distance_duration_s


def average_trimp(totals: SportTotals) -> float | None:
    """Mean Banister TRIMP of the workouts that have one (outliers above 200 left out)."""
    if not totals.trimp_count:
        return None
    return totals.trimp_sum / totals.trimp_count


def average_pte(totals: SportTotals) -> float | None:
    """Mean Suunto Peak Training Effect (Firstbeat, 1.0-5.0) of the workouts that have one."""
    if not totals.pte_count:
        return None
    return totals.pte_sum / totals.pte_count
