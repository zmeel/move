"""Smoothing over time and the grade of the terrain, for the speed model (SPEC section 8.0.1).

GPS speed and elevation jump from second to second. The speed model uses values averaged
over about 30 s, as SPEC 8.0.1 asks, and the grade over the same stretch.
"""

from collections.abc import Sequence
from datetime import datetime

SMOOTHING_WINDOW_S = 30.0
MIN_GRADE_DISTANCE_M = 10.0  # over a shorter stretch, elevation noise dominates the grade
MAX_ABS_GRADE = 0.30  # steeper than 30 % is not walkable or rideable: a measurement error


def window_starts(timestamps: Sequence[datetime], window_s: float) -> list[int]:
    """For each sample, the index of the first sample at most window_s seconds earlier."""
    starts, first = [], 0
    for current in timestamps:
        while (current - timestamps[first]).total_seconds() > window_s:
            first += 1
        starts.append(first)
    return starts


def prefix_sums(values: Sequence[float | None]) -> tuple[list[float], list[int]]:
    """Running sums of the known values and running counts of them, both starting with 0."""
    sums, counts = [0.0], [0]
    for value in values:
        sums.append(sums[-1] + (value if value is not None else 0.0))
        counts.append(counts[-1] + (value is not None))
    return sums, counts


def rolling_mean(
    timestamps: Sequence[datetime],
    values: Sequence[float | None],
    window_s: float = SMOOTHING_WINDOW_S,
) -> list[float | None]:
    """Mean of the known values in the window ending at each sample (None if there are none)."""
    sums, counts = prefix_sums(values)
    means: list[float | None] = []
    for index, first in enumerate(window_starts(timestamps, window_s)):
        count = counts[index + 1] - counts[first]
        means.append((sums[index + 1] - sums[first]) / count if count else None)
    return means


def grade(rise_m: float, run_m: float) -> float:
    """Rise over horizontal distance, 0 on short stretches, limited to +-30 %."""
    if run_m < MIN_GRADE_DISTANCE_M:
        return 0.0
    return max(-MAX_ABS_GRADE, min(MAX_ABS_GRADE, rise_m / run_m))


def rolling_grades(
    timestamps: Sequence[datetime],
    distances_m: Sequence[float | None],
    elevations_m: Sequence[float | None],
    window_s: float = SMOOTHING_WINDOW_S,
) -> list[float]:
    """Grade over the window ending at each sample: elevation change / distance change."""
    grades = []
    for index, first in enumerate(window_starts(timestamps, window_s)):
        points = (distances_m[first], distances_m[index], elevations_m[first], elevations_m[index])
        if any(value is None for value in points):
            grades.append(0.0)
        else:
            grades.append(grade(points[3] - points[2], points[1] - points[0]))
    return grades
