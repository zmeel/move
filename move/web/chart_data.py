"""Turn the samples of a workout into chart series of at most ~1000 points.

Pure. Each point is the average of a bucket of consecutive samples, so a 3-hour walk
(about 11000 samples) stays light for the browser. Values stay in SI units.
"""

from collections.abc import Sequence
from datetime import datetime

MAX_CHART_POINTS = 1000


def bucket_bounds(sample_count: int, max_points: int = MAX_CHART_POINTS) -> list[tuple[int, int]]:
    """Split sample indexes into at most max_points consecutive (start, end) ranges."""
    bucket_count = min(sample_count, max_points)
    return [
        (index * sample_count // bucket_count, (index + 1) * sample_count // bucket_count)
        for index in range(bucket_count)
    ]


def average_or_none(values: Sequence[float | None]) -> float | None:
    """Average of the values that are present, or None when there are none."""
    present = [value for value in values if value is not None]
    return sum(present) / len(present) if present else None


def downsample(values: Sequence[float | None], bounds: list[tuple[int, int]]) -> list[float | None]:
    """Average a series per bucket."""
    return [average_or_none(values[start:end]) for start, end in bounds]


def elapsed_seconds(timestamps: Sequence[datetime]) -> list[float]:
    """Seconds since the first sample."""
    if not timestamps:
        return []
    return [(moment - timestamps[0]).total_seconds() for moment in timestamps]


def chart_series(
    timestamps: Sequence[datetime],
    series: dict[str, Sequence[float | None]],
    max_points: int = MAX_CHART_POINTS,
) -> dict[str, list[float | None]]:
    """Downsample every series that has data; 'elapsed_s' gives the x-axis."""
    bounds = bucket_bounds(len(timestamps), max_points)
    result = {"elapsed_s": downsample(elapsed_seconds(timestamps), bounds)}
    for name, values in series.items():
        if any(value is not None for value in values):
            result[name] = downsample(values, bounds)
    return result
