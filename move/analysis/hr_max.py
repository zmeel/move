"""Maximum heart rate: which value applies to a workout, and an estimate when none is known."""

from dataclasses import dataclass

TANAKA_INTERCEPT_BPM = 208.0
TANAKA_SLOPE_BPM_PER_YEAR = 0.7

HR_MAX_FROM_PROFILE = "profile"
HR_MAX_FROM_SUUNTO = "suunto"
HR_MAX_FROM_TANAKA = "tanaka"


@dataclass(frozen=True)
class HrMax:
    """A maximum heart rate and where it comes from (profile, suunto or tanaka)."""

    bpm: int
    source: str


def tanaka_hr_max(age_years: float) -> int:
    """HRmax = 208 - 0.7 x age (Tanaka, Monahan & Seals, 2001, J Am Coll Cardiol 37:153-156).

    Rounded to whole beats per minute.
    """
    return round(TANAKA_INTERCEPT_BPM - TANAKA_SLOPE_BPM_PER_YEAR * age_years)


def resolve_hr_max(
    profile_hr_max: int | None, suunto_hr_max: int | None, birth_year: int | None, year: int
) -> HrMax | None:
    """Pick the HRmax for a workout: profile, else Suunto's setting, else Tanaka's estimate."""
    if profile_hr_max:
        return HrMax(profile_hr_max, HR_MAX_FROM_PROFILE)
    if suunto_hr_max:
        return HrMax(suunto_hr_max, HR_MAX_FROM_SUUNTO)
    if birth_year:
        return HrMax(tanaka_hr_max(year - birth_year), HR_MAX_FROM_TANAKA)
    return None


def suunto_hr_max(raw_summary: dict) -> int | None:
    """The HRmax set on the watch at the time of the workout (hrdata.userMaxHR in the summary)."""
    value = (raw_summary.get("hrdata") or {}).get("userMaxHR")
    return value if isinstance(value, int) and value > 0 else None
