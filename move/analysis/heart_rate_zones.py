"""Heart rate zones and the time spent in each zone (SPEC section 8.2).

Five zones between six limits. Index 0 of a result is the time below zone 1;
indexes 1-5 are zones 1-5. A heart rate at or above the top limit counts as zone 5.
"""

from collections.abc import Sequence
from datetime import datetime
from statistics import median

# 50-60-70-80-90-100 % HRmax: the five-zone model of Edwards (1993), The Heart Rate
# Monitor Book, as used by most sports watches.
DEFAULT_ZONE_LIMITS_PCT = (50.0, 60.0, 70.0, 80.0, 90.0, 100.0)
# Zone analyses need heart rate for most of the workout (SPEC section 8.0).
MIN_HEART_RATE_COVERAGE = 0.8
# A sample stands for the time until the next one, up to 10 s or twice the usual interval
# (watches that record every 30 or 60 s). A longer gap is a pause: the sample before it
# counts the usual interval only, not the pause.
MAX_SAMPLE_INTERVAL_S = 10.0
PAUSE_FACTOR = 2.0
PERCENT = 100.0


def zone_limits_from_hr_max(
    hr_max_bpm: float, limits_pct: Sequence[float] = DEFAULT_ZONE_LIMITS_PCT
) -> list[float]:
    """Zone limits in bpm as a share of HRmax: limit = pct / 100 x HRmax."""
    return [pct / PERCENT * hr_max_bpm for pct in limits_pct]


def zone_limits_karvonen(
    hr_max_bpm: float, hr_rest_bpm: float, limits_pct: Sequence[float] = DEFAULT_ZONE_LIMITS_PCT
) -> list[float]:
    """Zone limits on heart rate reserve: HRrest + pct / 100 x (HRmax - HRrest).

    Source: Karvonen, Kentala & Mustala (1957), Ann Med Exp Biol Fenn 35:307-315.
    """
    reserve_bpm = hr_max_bpm - hr_rest_bpm
    return [hr_rest_bpm + pct / PERCENT * reserve_bpm for pct in limits_pct]


def usual_interval_s(intervals_s: Sequence[float]) -> float:
    """The median of the positive intervals between samples; 0 without any."""
    positive = [interval for interval in intervals_s if interval > 0]
    return median(positive) if positive else 0.0


def longest_sample_interval_s(intervals_s: Sequence[float]) -> float:
    """The longest gap that still counts fully: 10 s, or twice the median interval if longer."""
    return max(MAX_SAMPLE_INTERVAL_S, PAUSE_FACTOR * usual_interval_s(intervals_s))


def sample_durations_s(timestamps: Sequence[datetime]) -> list[float]:
    """Seconds each sample stands for: until the next sample; before a pause the usual interval.

    The last sample gets 0.
    """
    intervals_s = [
        (following - current).total_seconds()
        for current, following in zip(timestamps, timestamps[1:], strict=False)
    ]
    cap_s, usual_s = longest_sample_interval_s(intervals_s), usual_interval_s(intervals_s)
    durations = [interval_s if interval_s <= cap_s else usual_s for interval_s in intervals_s]
    return [*durations, 0.0] if timestamps else []


def zone_index(heart_rate_bpm: float, limits_bpm: Sequence[float]) -> int:
    """Return 0 below zone 1, else the zone number (1-5); above HRmax is zone 5."""
    if heart_rate_bpm < limits_bpm[0]:
        return 0
    for zone in range(1, len(limits_bpm)):
        if heart_rate_bpm < limits_bpm[zone]:
            return zone
    return len(limits_bpm) - 1


def time_in_zones_s(
    heart_rates_bpm: Sequence[float | None],
    durations_s: Sequence[float],
    limits_bpm: Sequence[float],
) -> list[float]:
    """Sum the duration of every sample with a heart rate into its zone (index 0 = below)."""
    totals_s = [0.0] * len(limits_bpm)
    for heart_rate_bpm, duration_s in zip(heart_rates_bpm, durations_s, strict=True):
        if heart_rate_bpm is not None:
            totals_s[zone_index(heart_rate_bpm, limits_bpm)] += duration_s
    return totals_s
