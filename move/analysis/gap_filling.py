"""Filling short gaps in the sample columns, for watches that write values in turns.

A Suunto Ambit3 writes speed in one record and position or distance in the next (about 3 s
apart), so fewer than half of its samples carry a speed. Holding the last measured speed for a
few seconds, and interpolating distance and elevation between their known neighbours, gives
the speed model (SPEC 8.0.1) a complete series without inventing values across real gaps.
"""

from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime

from move.analysis.workout_intensity import WorkoutSeries

MAX_HOLD_S = 10.0  # a measured speed also stands for the samples up to 10 s after it
MAX_INTERPOLATION_GAP_S = 30.0  # the smoothing window of the speed model (SPEC 8.0.1)


def held_forward(
    timestamps: Sequence[datetime],
    values: Sequence[float | None],
    max_hold_s: float = MAX_HOLD_S,
) -> list[float | None]:
    """Each missing value takes the last known one, if that is at most max_hold_s older."""
    result: list[float | None] = []
    last_value, last_time = None, None
    for time, value in zip(timestamps, values, strict=True):
        if value is not None:
            last_value, last_time = value, time
        elif last_time is None or (time - last_time).total_seconds() > max_hold_s:
            last_value = None
        result.append(value if value is not None else last_value)
    return result


def known_neighbours(values: Sequence[float | None]) -> tuple[list[int | None], list[int | None]]:
    """Per index: the nearest index with a known value at or before it, and at or after it."""
    before: list[int | None] = []
    latest = None
    for index, value in enumerate(values):
        latest = index if value is not None else latest
        before.append(latest)
    after: list[int | None] = [None] * len(values)
    upcoming = None
    for index in reversed(range(len(values))):
        upcoming = index if values[index] is not None else upcoming
        after[index] = upcoming
    return before, after


def interpolated(
    timestamps: Sequence[datetime],
    values: Sequence[float | None],
    max_gap_s: float = MAX_INTERPOLATION_GAP_S,
) -> list[float | None]:
    """Missing values on the straight line between their known neighbours, over short gaps."""
    before, after = known_neighbours(values)
    result = list(values)
    for index, value in enumerate(values):
        first, last = before[index], after[index]
        if value is not None or first is None or last is None:
            continue
        gap_s = (timestamps[last] - timestamps[first]).total_seconds()
        if gap_s <= max_gap_s:
            share = (timestamps[index] - timestamps[first]).total_seconds() / gap_s
            result[index] = values[first] + share * (values[last] - values[first])
    return result


def filled_series(series: WorkoutSeries) -> WorkoutSeries:
    """The series with speed held forward and distance and elevation interpolated."""
    return replace(
        series,
        speeds_ms=held_forward(series.timestamps, series.speeds_ms),
        distances_m=interpolated(series.timestamps, series.distances_m),
        elevations_m=interpolated(series.timestamps, series.elevations_m),
    )
