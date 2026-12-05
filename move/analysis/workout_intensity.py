"""Intensity per sample of one workout, from the source chosen in SPEC 8.0.

Every source gives the same shape: HRr (for TRIMP), MET (for MET-minutes), the value the zone
limits apply to, and the guideline minutes. The MET table gives one 'sample' for the whole workout.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from move.analysis import guideline, smoothing, speed_model, trimp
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
    """Per sample: duration, HRr, MET and the value the zone limits apply to."""

    durations_s: list[float]
    hrr: list[float | None]
    mets: list[float | None]
    zone_levels: list[float | None]
    zone_limits: list[float] | None
    minutes: guideline.IntensityMinutes
    estimated_power_w: list[float | None] | None = None


def met_from_hrr(hrr: float | None, vo2max: float | None) -> float | None:
    """MET via VO2 = 3.5 + HRr x (VO2max - 3.5), as %HRR ~ %VO2R (Swain & Leutholtz, 1997)."""
    if hrr is None or vo2max is None:
        return None
    return speed_model.met_from_vo2(RESTING_VO2 + hrr * (vo2max - RESTING_VO2))


def heart_rate_zone_limits(athlete: Athlete, zones: ZoneModel) -> list[float]:
    """Zone limits in bpm; Karvonen needs a resting heart rate, else % HRmax is used."""
    if zones.method == ZONES_ON_KARVONEN and athlete.hr_rest_bpm is not None:
        return zone_limits_karvonen(athlete.hr_max_bpm, athlete.hr_rest_bpm, zones.limits_pct)
    return zone_limits_from_hr_max(athlete.hr_max_bpm, zones.limits_pct)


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
    return Intensity(durations_s, hrr, mets, list(series.heart_rates_bpm), limits, minutes)


def sample_vo2(
    sport_code: str, speed_ms: float, grade: float, power_w: float | None, athlete: Athlete
) -> float:
    """VO2 of one sample: ACSM walking, or ACSM cycling from the modelled power."""
    if sport_code == "walking":
        return speed_model.walking_vo2(speed_ms, grade)
    return speed_model.cycling_vo2(power_w or 0.0, athlete.weight_kg)


def modelled_power(
    series: WorkoutSeries,
    speeds: list[float | None],
    grades: list[float],
    athlete: Athlete,
    model: CyclingModel,
) -> list[float | None]:
    """Cycling power per sample from the physical model (SPEC 8.0.1)."""
    total_mass_kg = athlete.weight_kg + model.bike_kg
    powers: list[float | None] = []
    for index, speed_ms in enumerate(speeds):
        density = speed_model.air_density(series.temperatures_c[index], series.elevations_m[index])
        powers.append(
            None
            if speed_ms is None
            else speed_model.cycling_power_w(speed_ms, grades[index], total_mass_kg, density, model)
        )
    return powers


def estimated_vo2(
    series: WorkoutSeries, sport_code: str, athlete: Athlete, model: CyclingModel
) -> tuple[list[float | None], list[float | None] | None]:
    """VO2 per sample from speed and grade (smoothed over 30 s), and the modelled cycling power."""
    speeds = smoothing.rolling_mean(series.timestamps, series.speeds_ms)
    grades = smoothing.rolling_grades(series.timestamps, series.distances_m, series.elevations_m)
    powers = None
    if sport_code == "cycling":
        powers = modelled_power(series, speeds, grades, athlete, model)
    vo2s = []
    for index, speed_ms in enumerate(speeds):
        power_w = powers[index] if powers else None
        vo2s.append(
            None
            if speed_ms is None
            else sample_vo2(sport_code, speed_ms, grades[index], power_w, athlete)
        )
    return vo2s, powers


def reserve_from_vo2(vo2: float | None, vo2max: float | None) -> float | None:
    """%VO2R of one sample, or None without VO2 or VO2max."""
    if vo2 is None or vo2max is None:
        return None
    return speed_model.vo2_reserve_fraction(vo2, vo2max)


def speed_model_intensity(
    series: WorkoutSeries,
    durations_s: list[float],
    sport_code: str,
    athlete: Athlete,
    model: CyclingModel,
) -> Intensity:
    """Intensity estimated from speed and grade (SPEC 8.0.1); zone levels are %VO2R x 100."""
    vo2s, powers = estimated_vo2(series, sport_code, athlete, model)
    mets = [None if vo2 is None else speed_model.met_from_vo2(vo2) for vo2 in vo2s]
    hrr = [reserve_from_vo2(vo2, athlete.vo2max) for vo2 in vo2s]
    levels = [None if value is None else value * PERCENT for value in hrr]
    minutes = guideline.minutes_by_met(mets, durations_s)
    return Intensity(durations_s, hrr, mets, levels, None, minutes, powers)


def met_table_intensity(duration_s: float, default_met: float, athlete: Athlete) -> Intensity:
    """One MET value for the whole workout, from the Compendium (Ainsworth et al., 2011)."""
    hrr = None if athlete.vo2max is None else trimp.met_table_hrr(default_met, athlete.vo2max)
    minutes = guideline.minutes_by_met([default_met], [duration_s])
    return Intensity([duration_s], [hrr], [default_met], [None], None, minutes)
