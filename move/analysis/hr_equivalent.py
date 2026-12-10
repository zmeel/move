"""Heart rate equivalent of an estimated oxygen uptake, so estimated workouts fit HRmax zones.

With a resting heart rate: %HRR is close to %VO2R (Swain & Leutholtz, 1997, Med Sci Sports
Exerc 29:410-414), so HR = HRrest + %VO2R x (HRmax - HRrest). Without one: the regression of
Swain et al. (1994), Med Sci Sports Exerc 26:112-116: %HRmax = 0.64 x %VO2max + 37.
"""

from move.analysis.speed_model import vo2_reserve_fraction

PERCENT = 100.0
SWAIN_SLOPE = 0.64
SWAIN_INTERCEPT_PCT = 37.0


def hr_max_pct_from_reserve(vo2r_fraction: float, hr_rest_bpm: float, hr_max_bpm: float) -> float:
    """%HRmax = (HRrest + %VO2R x (HRmax - HRrest)) / HRmax x 100 (Swain & Leutholtz, 1997)."""
    heart_rate_bpm = hr_rest_bpm + vo2r_fraction * (hr_max_bpm - hr_rest_bpm)
    return heart_rate_bpm / hr_max_bpm * PERCENT


def hr_max_pct_from_vo2max_fraction(vo2max_fraction: float) -> float:
    """%HRmax = 0.64 x %VO2max + 37 (Swain et al., 1994); %VO2max limited to 0..100."""
    vo2max_pct = max(0.0, min(PERCENT, vo2max_fraction * PERCENT))
    return SWAIN_SLOPE * vo2max_pct + SWAIN_INTERCEPT_PCT


def estimated_hr_max_pct(
    vo2: float | None, vo2max: float | None, hr_rest_bpm: float | None, hr_max_bpm: float
) -> float | None:
    """%HRmax equivalent of one VO2 sample; None without VO2 or VO2max."""
    if vo2 is None or vo2max is None:
        return None
    if hr_rest_bpm is None:
        return hr_max_pct_from_vo2max_fraction(vo2 / vo2max)
    return hr_max_pct_from_reserve(vo2_reserve_fraction(vo2, vo2max), hr_rest_bpm, hr_max_bpm)
