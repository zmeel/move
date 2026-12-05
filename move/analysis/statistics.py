"""Simple statistics for the analyses, such as comparing our TRIMP with Suunto TSS (SPEC 8.3)."""

from collections.abc import Sequence
from math import sqrt

MIN_PAIRS = 3


def pearson_correlation(xs: Sequence[float], ys: Sequence[float]) -> float | None:
    """r = sum((x - mean x)(y - mean y)) / sqrt(sum((x - mean x)^2) x sum((y - mean y)^2)).

    None with fewer than 3 pairs or without variation.
    Source: Pearson (1895), Proc R Soc Lond 58:240-242.
    """
    if len(xs) != len(ys) or len(xs) < MIN_PAIRS:
        return None
    mean_x, mean_y = sum(xs) / len(xs), sum(ys) / len(ys)
    covariance = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys, strict=True))
    spread_x = sum((x - mean_x) ** 2 for x in xs)
    spread_y = sum((y - mean_y) ** 2 for y in ys)
    if spread_x == 0 or spread_y == 0:
        return None
    return covariance / sqrt(spread_x * spread_y)


def linear_trend_per_day(days: Sequence[float], values: Sequence[float]) -> float | None:
    """Slope of the least-squares line through (day, value): change per day; None below 3 points."""
    if len(days) != len(values) or len(days) < MIN_PAIRS:
        return None
    mean_day, mean_value = sum(days) / len(days), sum(values) / len(values)
    spread = sum((day - mean_day) ** 2 for day in days)
    if spread == 0:
        return None
    covariance = sum((d - mean_day) * (v - mean_value) for d, v in zip(days, values, strict=True))
    return covariance / spread
