"""Intensity estimated from speed and grade, for walking and cycling without heart rate.

SPEC 8.0.1: ACSM walking VO2, or cycling VO2 from the modelled power. Karvonen zones apply to
%VO2R x 100, which is close to %HRR; zones on HRmax apply to the %HRmax equivalent of VO2.
"""

from move.analysis import guideline, smoothing, speed_model
from move.analysis.hr_equivalent import estimated_hr_max_pct
from move.analysis.speed_model import CyclingModel
from move.analysis.workout_intensity import (
    PERCENT,
    ZONES_ON_KARVONEN,
    AnalysisSettings,
    Athlete,
    Intensity,
    WorkoutSeries,
)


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


def zone_levels_of(hrr: list[float | None], hr_max_pct: list[float | None], method: str) -> list:
    """%VO2R x 100 for Karvonen zones, the %HRmax equivalent for zones on HRmax."""
    if method == ZONES_ON_KARVONEN:
        return [None if value is None else value * PERCENT for value in hrr]
    return hr_max_pct


def speed_model_intensity(
    series: WorkoutSeries,
    durations_s: list[float],
    sport: str,
    athlete: Athlete,
    settings: AnalysisSettings,
) -> Intensity:
    """Intensity estimated from speed and grade (SPEC 8.0.1), with zone levels per zone model."""
    vo2s, powers = estimated_vo2(series, sport, athlete, settings.cycling)
    mets = [None if vo2 is None else speed_model.met_from_vo2(vo2) for vo2 in vo2s]
    hrr = [reserve_from_vo2(vo2, athlete.vo2max) for vo2 in vo2s]
    hr_max_pct = [
        estimated_hr_max_pct(vo2, athlete.vo2max, athlete.hr_rest_bpm, athlete.hr_max_bpm)
        for vo2 in vo2s
    ]
    method = settings.zones.method
    levels = zone_levels_of(hrr, hr_max_pct, method)
    minutes = guideline.minutes_by_met(mets, durations_s)
    method = method if any(level is not None for level in levels) else None
    return Intensity(durations_s, hrr, mets, levels, None, minutes, hr_max_pct, method, powers)
