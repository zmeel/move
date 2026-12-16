"""DFA alpha1 over a workout: in windows of two minutes, every 30 seconds.

Two-minute windows follow Rogers et al. (2021), Front Physiol 11:596567, who recalculated alpha1
in a moving two-minute window. The clock is the sum of the RR intervals as recorded, so a missed
beat still takes its time. Artefacts (rr_artefacts.py) are left out of each window; a window with
more than 5 % artefacts gets no alpha1, as more distorts it (Rogers et al. 2021, Sensors 21:821).
"""

from bisect import bisect_left, bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import accumulate

from move.analysis.dfa import dfa_alpha1
from move.analysis.rr_artefacts import artefact_flags

WINDOW_S = 120.0
STEP_S = 30.0
MAX_ARTEFACT_SHARE = 0.05
MS_PER_S = 1000.0
MS_PER_MINUTE = 60_000.0


@dataclass(frozen=True)
class DfaWindow:
    """One window: its middle in seconds from the first beat, mean heart rate of the clean beats,
    alpha1 (None with too many artefacts or too few beats) and the share of artefacts."""

    middle_s: float
    hr_bpm: float | None
    alpha1: float | None
    artefact_share: float


def beat_begin_times_s(rr_ms: Sequence[float]) -> list[float]:
    """Begin time of each beat in seconds, plus the end of the last beat."""
    return [total_ms / MS_PER_S for total_ms in accumulate(rr_ms, initial=0.0)]


def window_of(
    rr_ms: Sequence[float], flags: Sequence[bool], beats: range, middle_s: float
) -> DfaWindow:
    """alpha1 and heart rate of the beats in one window, without its artefacts."""
    clean = [rr_ms[index] for index in beats if not flags[index]]
    share = 1.0 - len(clean) / len(beats) if beats else 1.0
    hr_bpm = MS_PER_MINUTE * len(clean) / sum(clean) if clean else None
    alpha1 = dfa_alpha1(clean) if clean and share <= MAX_ARTEFACT_SHARE else None
    return DfaWindow(middle_s, hr_bpm, alpha1, share)


def window_starts_s(total_s: float) -> list[float]:
    """Starts of the windows that fit whole in the recording, STEP_S apart."""
    count = int((total_s - WINDOW_S) // STEP_S) + 1 if total_s >= WINDOW_S else 0
    return [index * STEP_S for index in range(count)]


def dfa_windows(rr_ms: Sequence[float]) -> list[DfaWindow]:
    """alpha1 in every two-minute window of the workout, a window each 30 seconds."""
    begins_s = beat_begin_times_s(rr_ms)
    flags = artefact_flags(rr_ms)
    windows = []
    for start_s in window_starts_s(begins_s[-1]):
        # The beats that begin at or after the start and end at or before the end of the window:
        # beat i ends where beat i + 1 begins.
        first = bisect_left(begins_s, start_s)
        last = bisect_right(begins_s, start_s + WINDOW_S) - 1
        middle_s = start_s + WINDOW_S / 2
        windows.append(window_of(rr_ms, flags, range(first, max(first, last)), middle_s))
    return windows
