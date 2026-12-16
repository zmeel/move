"""DFA alpha1 over a workout: in windows of two minutes, every 30 seconds.

Two-minute windows follow Rogers et al. (2021), Front Physiol 11:596567, who recalculated alpha1
in a moving two-minute window. The clock is the sum of the RR intervals as recorded, so a missed
beat still takes its time. Artefacts (rr_artefacts.py) are left out of each window; a window with
more than 5 % artefacts gets no alpha1, as more distorts it (Rogers et al. 2021, Sensors 21:821).

DFA assumes a stationary signal (Peng et al. 1995). DFA-1 removes a constant level per box, but
not a heart rate that rises or falls through the window: that raises alpha1 when beat-to-beat
variation is small, as it is during exercise. A window whose heart rate in the last 30 seconds
differs more than 10 bpm from the first 30 seconds therefore gets no alpha1 either.
"""

from bisect import bisect_left, bisect_right
from collections.abc import Sequence
from dataclasses import dataclass, replace
from itertools import accumulate

from move.analysis.dfa import dfa_alpha1
from move.analysis.rr_artefacts import artefact_flags

WINDOW_S = 120.0
STEP_S = 30.0
MAX_ARTEFACT_SHARE = 0.05
MAX_HR_CHANGE_BPM = 10.0
EDGE_S = 30.0  # the heart rate change compares the first and the last 30 seconds
MS_PER_S = 1000.0
MS_PER_MINUTE = 60_000.0


@dataclass(frozen=True)
class DfaWindow:
    """One window: its middle in seconds from the first beat, mean heart rate of the clean beats,
    alpha1 (None with too many artefacts, too few beats or an unstable heart rate), the share of
    artefacts and the heart rate change from the first to the last 30 seconds."""

    middle_s: float
    hr_bpm: float | None
    alpha1: float | None
    artefact_share: float
    hr_change_bpm: float | None = None

    @property
    def is_unstable(self) -> bool:
        """True when the heart rate changed too much within the window for alpha1."""
        return self.hr_change_bpm is not None and abs(self.hr_change_bpm) > MAX_HR_CHANGE_BPM


@dataclass(frozen=True)
class BeatSeries:
    """The RR intervals of a workout with their artefact flags and begin times."""

    rr_ms: Sequence[float]
    flags: Sequence[bool]
    begins_s: Sequence[float]


def beat_begin_times_s(rr_ms: Sequence[float]) -> list[float]:
    """Begin time of each beat in seconds, plus the end of the last beat."""
    return [total_ms / MS_PER_S for total_ms in accumulate(rr_ms, initial=0.0)]


def mean_hr_bpm(clean_rr_ms: Sequence[float]) -> float | None:
    """Mean heart rate of clean beats: 60000 x beats / summed RR in ms."""
    return MS_PER_MINUTE * len(clean_rr_ms) / sum(clean_rr_ms) if clean_rr_ms else None


def clean_between(series: BeatSeries, beats: range, from_s: float, to_s: float) -> list[float]:
    """The clean RR intervals of the beats that begin in [from_s, to_s)."""
    return [
        series.rr_ms[index]
        for index in beats
        if not series.flags[index] and from_s <= series.begins_s[index] < to_s
    ]


def hr_change_bpm(series: BeatSeries, beats: range, start_s: float) -> float | None:
    """Heart rate of the last 30 seconds of the window minus that of the first 30 seconds."""
    first = mean_hr_bpm(clean_between(series, beats, start_s, start_s + EDGE_S))
    end_s = start_s + WINDOW_S
    last = mean_hr_bpm(clean_between(series, beats, end_s - EDGE_S, end_s))
    return None if first is None or last is None else last - first


def window_of(series: BeatSeries, beats: range, start_s: float) -> DfaWindow:
    """alpha1 and heart rate of the beats in one window, without its artefacts."""
    clean = [series.rr_ms[index] for index in beats if not series.flags[index]]
    share = 1.0 - len(clean) / len(beats) if beats else 1.0
    change = hr_change_bpm(series, beats, start_s)
    window = DfaWindow(start_s + WINDOW_S / 2, mean_hr_bpm(clean), None, share, change)
    if not clean or share > MAX_ARTEFACT_SHARE or window.is_unstable:
        return window
    return replace(window, alpha1=dfa_alpha1(clean))


def window_starts_s(total_s: float) -> list[float]:
    """Starts of the windows that fit whole in the recording, STEP_S apart."""
    count = int((total_s - WINDOW_S) // STEP_S) + 1 if total_s >= WINDOW_S else 0
    return [index * STEP_S for index in range(count)]


def dfa_windows(rr_ms: Sequence[float]) -> list[DfaWindow]:
    """alpha1 in every two-minute window of the workout, a window each 30 seconds."""
    begins_s = beat_begin_times_s(rr_ms)
    series = BeatSeries(rr_ms, artefact_flags(rr_ms), begins_s)
    windows = []
    for start_s in window_starts_s(begins_s[-1]):
        # The beats that begin at or after the start and end at or before the end of the window:
        # beat i ends where beat i + 1 begins.
        first = bisect_left(begins_s, start_s)
        last = bisect_right(begins_s, start_s + WINDOW_S) - 1
        windows.append(window_of(series, range(first, max(first, last)), start_s))
    return windows
