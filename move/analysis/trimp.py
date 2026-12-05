"""Banister TRIMP: training load from intensity and time (SPEC section 8.3).

TRIMP = sum over samples of dt_min x HRr x a x e^(b x HRr), with a = 0.64, b = 1.92 for men
and a = 0.86, b = 1.67 for women. Source: Banister (1991), Modeling elite athletic performance,
in Physiological Testing of the High-Performance Athlete, pp. 403-424; the weighting factors
come from Morton, Fitz-Clarke & Banister (1990), J Appl Physiol 69:1171-1177.
"""

from collections.abc import Sequence
from math import exp

from move.analysis.speed_model import RESTING_VO2

SECONDS_PER_MINUTE = 60.0
WEIGHTING = {"male": (0.64, 1.92), "female": (0.86, 1.67)}


def heart_rate_reserve_fraction(
    heart_rate_bpm: float, hr_rest_bpm: float, hr_max_bpm: float
) -> float:
    """HRr = (HR - HRrest) / (HRmax - HRrest), limited to 0..1 (Karvonen et al., 1957)."""
    return max(0.0, min(1.0, (heart_rate_bpm - hr_rest_bpm) / (hr_max_bpm - hr_rest_bpm)))


def trimp_per_minute(hrr: float, sex: str) -> float:
    """Load of one minute at relative intensity HRr: HRr x a x e^(b x HRr)."""
    factor, exponent = WEIGHTING[sex]
    return hrr * factor * exp(exponent * hrr)


def banister_trimp(
    hrr_values: Sequence[float | None], durations_s: Sequence[float], sex: str
) -> float:
    """Sum of dt_min x HRr x a x e^(b x HRr) over the samples that have an intensity."""
    total = 0.0
    for hrr, duration_s in zip(hrr_values, durations_s, strict=True):
        if hrr is not None:
            total += duration_s / SECONDS_PER_MINUTE * trimp_per_minute(hrr, sex)
    return total


def met_table_hrr(met: float, vo2max: float) -> float:
    """HRr for a fixed MET value: (MET - 1) / (VO2max / 3.5 - 1), limited to 0..1 (SPEC 8.3)."""
    return max(0.0, min(1.0, (met - 1) / (vo2max / RESTING_VO2 - 1)))
