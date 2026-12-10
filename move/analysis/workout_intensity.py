"""Intensity per sample of one workout, from the source chosen in SPEC 8.0.

Every source gives the same shape: HRr (for TRIMP), MET (for MET-minutes), the value the zone
limits apply to, and the guideline minutes. The MET table gives one 'sample' for the whole workout.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from move.analysis import guideline, speed_model, trimp
from move.analysis.heart_rate_zones import (
    DEFAULT_ZONE_LIMITS_PCT,
    zone_limits_from_hr_max,
    zone_limits_karvonen,
)
from move.analysis.speed_model import RESTING_VO2, CyclingModel

PERCENT = 100.0
ZONES_ON_HR_MAX = "hr_max"
ZONES_ON_KARVONEN = "karvonen"


@dataclass(frozen=True)
class WorkoutSeries:
    """The cleaned samples of a workout, column by column, in SI units."""

    timestamps: Sequence[datetime]
    heart_rates_bpm: Sequence[float | None]
    speeds_ms: Sequence[float | None]
    elevations_m: Sequence[float | None]
    distances_m: Sequence[float | None]
    temperatures_c: Sequence[float | None]
    powers_w: Sequence[float | None]


@dataclass(frozen=True)
class Athlete:
    """Profile values valid on the workout date; None when unknown."""

    sex: str
    weight_kg: float | None
    hr_max_bpm: float
    hr_rest_bpm: float | None
    vo2max: float | None


@dataclass(frozen=True)
class ZoneModel:
    """Five zones as percentages of HRmax or of the heart rate reserve (Karvonen)."""

    method: str = ZONES_ON_HR_MAX
    limits_pct: tuple[float, ...] = DEFAULT_ZONE_LIMITS_PCT


@dataclass(frozen=True)
class AnalysisSettings:
    """Settings from the settings screen that change the analyses."""

    zones: ZoneModel = ZoneModel()
    cycling: CyclingModel = CyclingModel()


@dataclass(frozen=True)
class Intensity:
    """Per sample: duration, HRr, MET, the value the zone limits apply to and %HRmax.

    `zone_method` is the zone model really used: Karvonen falls back to %HRmax for a measured
    heart rate when the profile has no resting heart rate. None without zone times.
    """

    durations_s: list[float]
    hrr: list[float | None]
    mets: list[float | None]
    zone_levels: list[float | None]
    zone_limits: list[float] | None
    minutes: guideline.IntensityMinutes
    hr_max_pct: list[float | None]
    zone_method: str | None
    estimated_power_w: list[float | None] | None = None


def met_from_hrr(hrr: float | None, vo2max: float | None) -> float | None:
    """MET via VO2 = 3.5 + HRr x (VO2max - 3.5), as %HRR ~ %VO2R (Swain & Leutholtz, 1997)."""
    if hrr is None or vo2max is None:
        return None
    return speed_model.met_from_vo2(RESTING_VO2 + hrr * (vo2max - RESTING_VO2))


def heart_rate_zone_method(athlete: Athlete, zones: ZoneModel) -> str:
    """Karvonen needs a resting heart rate; without one the zones are on %HRmax."""
    if zones.method == ZONES_ON_KARVONEN and athlete.hr_rest_bpm is not None:
        return ZONES_ON_KARVONEN
    return ZONES_ON_HR_MAX


def heart_rate_zone_limits(athlete: Athlete, zones: ZoneModel) -> list[float]:
    """Zone limits in bpm, on the heart rate reserve (Karvonen) or on HRmax."""
    if heart_rate_zone_method(athlete, zones) == ZONES_ON_KARVONEN:
        return zone_limits_karvonen(athlete.hr_max_bpm, athlete.hr_rest_bpm, zones.limits_pct)
    return zone_limits_from_hr_max(athlete.hr_max_bpm, zones.limits_pct)


def percent_of_hr_max(heart_rate_bpm: float | None, hr_max_bpm: float) -> float | None:
    """Heart rate as a percentage of HRmax."""
    return None if heart_rate_bpm is None else heart_rate_bpm / hr_max_bpm * PERCENT


def reserve_fraction(heart_rate: float | None, athlete: Athlete) -> float | None:
    """HRr of one sample, or None without heart rate or resting heart rate."""
    if heart_rate is None or athlete.hr_rest_bpm is None:
        return None
    return trimp.heart_rate_reserve_fraction(heart_rate, athlete.hr_rest_bpm, athlete.hr_max_bpm)


def heart_rate_intensity(
    series: WorkoutSeries, durations_s: list[float], athlete: Athlete, zones: ZoneModel
) -> Intensity:
    """Intensity from measured heart rate (SPEC 8.2, 8.3, 8.4)."""
    hrr = [reserve_fraction(heart_rate, athlete) for heart_rate in series.heart_rates_bpm]
    mets = [met_from_hrr(value, athlete.vo2max) for value in hrr]
    minutes = guideline.minutes_by_heart_rate(
        series.heart_rates_bpm, durations_s, athlete.hr_max_bpm
    )
    limits = heart_rate_zone_limits(athlete, zones)
    hr_max_pct = [percent_of_hr_max(hr, athlete.hr_max_bpm) for hr in series.heart_rates_bpm]
    method = heart_rate_zone_method(athlete, zones)
    levels = list(series.heart_rates_bpm)
    return Intensity(durations_s, hrr, mets, levels, limits, minutes, hr_max_pct, method)


def met_table_intensity(duration_s: float, default_met: float, athlete: Athlete) -> Intensity:
    """One MET value for the whole workout, from the Compendium (Ainsworth et al., 2011)."""
    hrr = None if athlete.vo2max is None else trimp.met_table_hrr(default_met, athlete.vo2max)
    minutes = guideline.minutes_by_met([default_met], [duration_s])
    return Intensity([duration_s], [hrr], [default_met], [None], None, minutes, [None], None)
