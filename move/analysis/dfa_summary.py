"""What DFA alpha1 says about one workout: the heart rate at the aerobic threshold (HRVT1), the
median alpha1, the time per alpha1 zone and how clean the recording was.

HRVT1 is the heart rate at which alpha1 crosses 0.75, taken from a least-squares line of alpha1
on heart rate (Rogers et al. 2021, Front Physiol 11:596567). Their protocol is a ramp test; in an
ordinary workout the estimate holds only when the workout itself spans the threshold, so this
needs windows on both sides of 0.75 and gives no value outside the heart rates measured.
The zones follow Gronwald et al. (2020), Front Physiol 11:550572: alpha1 above 0.75 is below the
aerobic threshold, 0.75 to 0.5 between the thresholds, below 0.5 above the anaerobic threshold.
Individual alpha1 at the thresholds varies (Rogers & Gronwald 2022, Front Physiol 13:879071), so
an athlete profile may set other levels after a test; Alpha1Levels carries them.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from statistics import median

from move.analysis.dfa_windows import MAX_ARTEFACT_SHARE, STEP_S, DfaWindow

AEROBIC_ALPHA1 = 0.75
ANAEROBIC_ALPHA1 = 0.5
MIN_WINDOWS_EACH_SIDE = 3


@dataclass(frozen=True)
class Alpha1Levels:
    """alpha1 at the aerobic and at the anaerobic threshold; 0.75 and 0.5 unless measured."""

    aerobic: float = AEROBIC_ALPHA1
    anaerobic: float = ANAEROBIC_ALPHA1

    @property
    def fit_max(self) -> float:
        """Top of the HRVT1 fit: as far above the aerobic level as the anaerobic is below it
        (1.0 for 0.75 and 0.5), the range where alpha1 falls steadily with intensity."""
        return 2 * self.aerobic - self.anaerobic


DEFAULT_LEVELS = Alpha1Levels()


@dataclass(frozen=True)
class DfaSummary:
    """Windows with alpha1; windows without (artefacts, too few beats, unstable heart rate) and
    how many of those only for an unstable heart rate; the mean share of artefact beats per window;
    median alpha1; HRVT1 in bpm (None when the workout does not show it); and seconds above the
    aerobic level, between the levels and below the anaerobic level."""

    window_count: int
    skipped_count: int
    unstable_count: int
    artefact_share: float
    alpha1_median: float | None
    hrvt1_bpm: float | None
    zone_times_s: tuple[int, int, int]


def line_crossing(hr_bpm: Sequence[float], alpha1: Sequence[float], level: float) -> float | None:
    """HR where the least-squares line alpha1 = a + b x HR reaches level; None unless it falls."""
    mean_hr, mean_alpha1 = sum(hr_bpm) / len(hr_bpm), sum(alpha1) / len(alpha1)
    spread = sum((hr - mean_hr) ** 2 for hr in hr_bpm)
    if spread == 0:
        return None
    pairs = zip(hr_bpm, alpha1, strict=True)
    slope = sum((hr - mean_hr) * (value - mean_alpha1) for hr, value in pairs) / spread
    return None if slope >= 0 else mean_hr + (level - mean_alpha1) / slope


def hrvt1_bpm(windows: Sequence[DfaWindow], levels: Alpha1Levels = DEFAULT_LEVELS) -> float | None:
    """Heart rate at the aerobic level (Rogers et al. 2021: alpha1 = 0.75), only from windows
    between the anaerobic level and fit_max, at least three on each side, within the HR used."""
    used = [w for w in windows if levels.anaerobic <= w.alpha1 <= levels.fit_max]
    above = sum(w.alpha1 >= levels.aerobic for w in used)
    if min(above, len(used) - above) < MIN_WINDOWS_EACH_SIDE:
        return None
    hr_bpm = [w.hr_bpm for w in used]
    crossing = line_crossing(hr_bpm, [w.alpha1 for w in used], levels.aerobic)
    if crossing is None or not min(hr_bpm) <= crossing <= max(hr_bpm):
        return None
    return crossing


def zone_times_s(
    windows: Sequence[DfaWindow], levels: Alpha1Levels = DEFAULT_LEVELS
) -> tuple[int, int, int]:
    """Seconds with alpha1 above the aerobic level, between the levels (both included) and below
    the anaerobic level; each window counts for the 30 s until the next (Gronwald et al. 2020)."""
    above = sum(w.alpha1 > levels.aerobic for w in windows)
    below = sum(w.alpha1 < levels.anaerobic for w in windows)
    between = len(windows) - above - below
    return (int(above * STEP_S), int(between * STEP_S), int(below * STEP_S))


def only_unstable(window: DfaWindow) -> bool:
    """True when the window lost its alpha1 only because its heart rate changed too much."""
    return window.is_unstable and window.artefact_share <= MAX_ARTEFACT_SHARE


def dfa_summary(windows: Sequence[DfaWindow], levels: Alpha1Levels = DEFAULT_LEVELS) -> DfaSummary:
    """Summary of the windows of one workout (dfa_windows.py) at the athlete's alpha1 levels."""
    valid = [w for w in windows if w.alpha1 is not None and w.hr_bpm is not None]
    shares = [w.artefact_share for w in windows]
    return DfaSummary(
        window_count=len(valid),
        skipped_count=len(windows) - len(valid),
        unstable_count=sum(only_unstable(w) for w in windows),
        artefact_share=sum(shares) / len(shares) if shares else 0.0,
        alpha1_median=median(w.alpha1 for w in valid) if valid else None,
        hrvt1_bpm=hrvt1_bpm(valid, levels),
        zone_times_s=zone_times_s(valid, levels),
    )
