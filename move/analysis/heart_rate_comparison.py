"""Compare the heart rate of people who trained together, on one shared time grid.

Times are offsets in seconds from the start of the session (the earliest start), so the
curves of two watches line up on the clock. Pure: lists in, numbers out.
"""

from collections.abc import Sequence

PERCENT = 100.0
MIN_WINDOW_COVERAGE = 0.8  # share of a window that needs heart rate to count


def mean_or_none(values: Sequence[float | None]) -> float | None:
    """Average of the values that are present, or None."""
    present = [value for value in values if value is not None]
    return sum(present) / len(present) if present else None


def grid_averages(
    offsets_s: Sequence[float], values: Sequence[float | None], step_s: float, point_count: int
) -> list[float | None]:
    """Average per time slot [i × step, (i + 1) × step); None for a slot without values."""
    slots: list[list[float]] = [[] for _ in range(point_count)]
    for offset_s, value in zip(offsets_s, values, strict=True):
        index = int(offset_s // step_s)
        if value is not None and 0 <= index < point_count:
            slots[index].append(value)
    return [sum(slot) / len(slot) if slot else None for slot in slots]


def percent_of_max(values: Sequence[float | None], hr_max_bpm: float) -> list[float | None]:
    """Relative heart rate: %HRmax = HR / HRmax × 100."""
    return [None if value is None else value / hr_max_bpm * PERCENT for value in values]


def heart_rate_drift_pct(
    offsets_s: Sequence[float], heart_rates: Sequence[float | None], duration_s: float
) -> float | None:
    """Cardiovascular drift: (mean HR 2nd half − mean HR 1st half) / mean HR 1st half × 100.

    Source: Coyle & González-Alonso (2001), Exerc Sport Sci Rev 29:88-92.
    """
    half_s = duration_s / 2
    pairs = list(zip(offsets_s, heart_rates, strict=True))
    first = mean_or_none([hr for offset_s, hr in pairs if offset_s < half_s])
    second = mean_or_none([hr for offset_s, hr in pairs if offset_s >= half_s])
    if not first or second is None:
        return None
    return (second - first) / first * PERCENT


def best_window_mean(values: Sequence[float | None], window_points: int) -> float | None:
    """The highest mean over `window_points` consecutive slots with heart rate in at least 80 %."""
    best = None
    for start in range(len(values) - window_points + 1):
        window = [value for value in values[start : start + window_points] if value is not None]
        if len(window) >= MIN_WINDOW_COVERAGE * window_points:
            mean = sum(window) / len(window)
            best = mean if best is None else max(best, mean)
    return best


def paired_values(
    first: Sequence[float | None], second: Sequence[float | None]
) -> tuple[list[float], list[float]]:
    """The slots where both curves have a value, as two lists (for a correlation)."""
    pairs = [(a, b) for a, b in zip(first, second, strict=True) if a is not None and b is not None]
    return [a for a, _ in pairs], [b for _, b in pairs]
