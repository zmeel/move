"""Estimate a person's alpha1 at a threshold from many workouts with a known threshold heart rate.

Each window is placed at its heart rate relative to the threshold of its own workout (Suunto
ZoneSense gives one per workout), which removes differences between days and sports. A
least-squares line of alpha1 on that relative heart rate, over windows within 10 bpm of the
threshold, gives alpha1 at the threshold as its value at 0 bpm: unlike a mean of nearby windows,
this is not biased when more windows lie on one side. Individual alpha1 at the thresholds
varies between people (Rogers & Gronwald 2022, Front Physiol 13:879071); the reference
threshold has to come from elsewhere, so the result is only as good as that reference.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from statistics import quantiles

NEAR_THRESHOLD_BPM = 10.0  # windows used for the line
CORE_BPM = 2.5  # windows used for the spread
MIN_WINDOWS_EACH_SIDE = 50
MIN_SESSIONS = 10
QUARTERS = 4


@dataclass(frozen=True)
class SessionWindows:
    """The heart rate and alpha1 of the windows of one workout, and its threshold heart rate."""

    hr_bpm: Sequence[float]
    alpha1: Sequence[float]
    threshold_bpm: float


@dataclass(frozen=True)
class LevelEstimate:
    """alpha1 at the threshold (None without enough data), the middle half of the windows
    close to it, and how many windows below and above and how many workouts were used."""

    alpha1: float | None
    spread: tuple[float, float] | None
    below_count: int
    above_count: int
    session_count: int


def near_windows(sessions: Sequence[SessionWindows]) -> tuple[list[tuple[float, float]], int]:
    """(heart rate minus threshold, alpha1) within 10 bpm, and the number of workouts with any."""
    pairs, used = [], 0
    for session in sessions:
        before = len(pairs)
        for hr, alpha1 in zip(session.hr_bpm, session.alpha1, strict=True):
            relative_bpm = hr - session.threshold_bpm
            if abs(relative_bpm) <= NEAR_THRESHOLD_BPM:
                pairs.append((relative_bpm, alpha1))
        if len(pairs) > before:
            used += 1
    return pairs, used


def value_at_zero(pairs: Sequence[tuple[float, float]]) -> float:
    """Least-squares line alpha1 = a + b x, evaluated at x = 0: a = mean(y) - b mean(x)."""
    mean_x = sum(x for x, _ in pairs) / len(pairs)
    mean_y = sum(y for _, y in pairs) / len(pairs)
    spread_x = sum((x - mean_x) ** 2 for x, _ in pairs)
    if spread_x == 0:
        return mean_y
    slope = sum((x - mean_x) * (y - mean_y) for x, y in pairs) / spread_x
    return mean_y - slope * mean_x


def core_spread(pairs: Sequence[tuple[float, float]]) -> tuple[float, float] | None:
    """First and third quartile of alpha1 within 2.5 bpm of the threshold."""
    core = [alpha1 for relative_bpm, alpha1 in pairs if abs(relative_bpm) <= CORE_BPM]
    if len(core) < QUARTERS:
        return None
    first, _, third = quantiles(core, n=QUARTERS)
    return first, third


def level_at_threshold(sessions: Sequence[SessionWindows]) -> LevelEstimate:
    """alpha1 at the threshold, only with 50 windows on each side from at least 10 workouts."""
    pairs, session_count = near_windows(sessions)
    below = sum(relative_bpm < 0 for relative_bpm, _ in pairs)
    above = len(pairs) - below
    enough = min(below, above) >= MIN_WINDOWS_EACH_SIDE and session_count >= MIN_SESSIONS
    return LevelEstimate(
        alpha1=value_at_zero(pairs) if enough else None,
        spread=core_spread(pairs) if enough else None,
        below_count=below,
        above_count=above,
        session_count=session_count,
    )
