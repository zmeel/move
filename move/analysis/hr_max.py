"""Estimate maximum heart rate when neither the profile nor Suunto provides one."""

TANAKA_INTERCEPT_BPM = 208.0
TANAKA_SLOPE_BPM_PER_YEAR = 0.7


def tanaka_hr_max(age_years: float) -> int:
    """HRmax = 208 - 0.7 x age (Tanaka, Monahan & Seals, 2001, J Am Coll Cardiol 37:153-156).

    Rounded to whole beats per minute.
    """
    return round(TANAKA_INTERCEPT_BPM - TANAKA_SLOPE_BPM_PER_YEAR * age_years)
