"""Detrended fluctuation analysis (DFA) of RR intervals: the short-term scaling exponent alpha1.

Peng et al. (1995), Chaos 5:82-87. The RR series minus its mean is summed into a profile y(k).
The profile is cut into boxes of n beats; in each box a straight line is fitted and F(n) is the
root mean square of what the lines leave. alpha1 is the slope of log F(n) against log n for
4 <= n <= 16 beats. About 1.0 at rest and easy exercise, 0.75 near the aerobic threshold and 0.5
near the anaerobic threshold (Gronwald et al. 2020, Front Physiol 11:550572).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import accumulate
from math import log10, sqrt

SHORT_BOX_SIZES = tuple(range(4, 17))  # alpha1: boxes of 4 to 16 beats (Peng et al. 1995)


@dataclass(frozen=True)
class PrefixSums:
    """Running sums of y, y^2 and k*y over the profile, so each box costs a few subtractions."""

    values: list[float]
    squares: list[float]
    weighted: list[float]


def integrated_profile(rr_ms: Sequence[float]) -> list[float]:
    """y(k) = sum of (RR_i - mean RR) for i <= k (Peng et al. 1995)."""
    mean_ms = sum(rr_ms) / len(rr_ms)
    return list(accumulate(beat_ms - mean_ms for beat_ms in rr_ms))


def prefix_sums(profile: Sequence[float]) -> PrefixSums:
    """Sums of y, y^2 and k*y over the first k points, for k = 0 .. len(profile)."""
    return PrefixSums(
        list(accumulate(profile, initial=0.0)),
        list(accumulate((y * y for y in profile), initial=0.0)),
        list(accumulate((k * y for k, y in enumerate(profile)), initial=0.0)),
    )


def box_residual(sums: PrefixSums, start: int, size: int) -> float:
    """Sum of squared residuals of the least-squares line through one box of the profile.

    RSS = Syy - Sy^2/n - Sxy^2/Sxx, with x the place in the box, Sxy centred and
    Sxx = n(n^2 - 1)/12, the sum of (x - mean x)^2 over 0 .. n-1.
    """
    end = start + size
    sum_y = sums.values[end] - sums.values[start]
    sum_yy = sums.squares[end] - sums.squares[start]
    sum_xy = sums.weighted[end] - sums.weighted[start] - start * sum_y
    centred_xy = sum_xy - (size - 1) / 2 * sum_y
    spread_x = size * (size * size - 1) / 12
    return max(0.0, sum_yy - sum_y * sum_y / size - centred_xy * centred_xy / spread_x)


def fluctuation(sums: PrefixSums, length: int, size: int) -> float:
    """F(n): root mean square of the residuals over all whole boxes of n beats from the start."""
    boxes = length // size
    total = sum(box_residual(sums, box * size, size) for box in range(boxes))
    return sqrt(total / (boxes * size))


def scaling_exponent(sizes: Sequence[int], fluctuations: Sequence[float]) -> float | None:
    """Slope of the least-squares line through (log10 n, log10 F(n)); None without variation."""
    if any(value <= 0 for value in fluctuations):
        return None
    xs = [log10(size) for size in sizes]
    ys = [log10(value) for value in fluctuations]
    mean_x, mean_y = sum(xs) / len(xs), sum(ys) / len(ys)
    spread = sum((x - mean_x) ** 2 for x in xs)
    return sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys, strict=True)) / spread


def dfa_alpha1(rr_ms: Sequence[float]) -> float | None:
    """alpha1 of an RR series (Peng et al. 1995); None when it is too short or does not vary."""
    if len(rr_ms) < 2 * SHORT_BOX_SIZES[-1]:
        return None
    sums = prefix_sums(integrated_profile(rr_ms))
    values = [fluctuation(sums, len(rr_ms), size) for size in SHORT_BOX_SIZES]
    return scaling_exponent(SHORT_BOX_SIZES, values)
