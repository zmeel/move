"""All derived values of one workout, from its samples and the athlete's profile (SPEC 8.0-8.5).

Pure: the caller loads the samples, the profile valid on the workout date and the settings.
"""

from dataclasses import dataclass, field

from move.analysis import intensity_source, trimp
from move.analysis.estimated_intensity import speed_model_intensity
from move.analysis.gap_filling import filled_series
from move.analysis.heart_rate_zones import sample_durations_s, time_in_zones_s
from move.analysis.intensity_source import HEART_RATE, MET_TABLE, SPEED_MODEL
from move.analysis.three_zone import seiler_zone_times
from move.analysis.workout_intensity import (
    AnalysisSettings,
    Athlete,
    Intensity,
    WorkoutSeries,
    ZoneModel,
    heart_rate_intensity,
    met_table_intensity,
)
from move.analysis.workout_performance import (
    efficiency_measures,
    speed_and_power_measures,
    speed_coverage,
)

SECONDS_PER_MINUTE = 60.0


@dataclass(frozen=True)
class WorkoutFacts:
    """What the workout summary tells: sport, duration, heart rate coverage, MET of the sport."""

    sport_code: str
    duration_s: float
    hr_coverage: float
    default_met: float


@dataclass(frozen=True)
class WorkoutMetricsResult:
    """Derived values; None where the data or the profile does not allow a value."""

    intensity_source: str
    trimp: float | None
    met_minutes: float | None
    moderate_min: float
    vigorous_min: float
    time_in_zones_s: list[int] | None
    seiler_zones_s: list[int] | None = None
    zone_method: str | None = None
    efficiency_factor: float | None = None
    decoupling_pct: float | None = None
    flat_speed_ms: float | None = None
    estimated_power_w: float | None = None
    best_power_w: dict[int, float] = field(default_factory=dict)


def choose_source(series: WorkoutSeries, facts: WorkoutFacts, athlete: Athlete) -> str:
    """The SPEC 8.0 rule; cycling without body weight cannot use the power model."""
    source = intensity_source.choose_intensity_source(
        facts.sport_code, facts.hr_coverage, speed_coverage(series)
    )
    if source == SPEED_MODEL and facts.sport_code == "cycling" and athlete.weight_kg is None:
        return MET_TABLE
    return source


def intensity_for(
    source: str,
    series: WorkoutSeries,
    facts: WorkoutFacts,
    athlete: Athlete,
    settings: AnalysisSettings,
) -> Intensity:
    """The per-sample intensity of the chosen source."""
    durations_s = sample_durations_s(series.timestamps)
    if source == HEART_RATE:
        return heart_rate_intensity(series, durations_s, athlete, settings.zones)
    if source == SPEED_MODEL:
        return speed_model_intensity(series, durations_s, facts.sport_code, athlete, settings)
    return met_table_intensity(facts.duration_s, facts.default_met, athlete)


def met_minutes(intensity: Intensity) -> float | None:
    """Sum of MET x minutes over the samples with a MET value; None if there are none."""
    pairs = zip(intensity.mets, intensity.durations_s, strict=True)
    known = [met * duration_s / SECONDS_PER_MINUTE for met, duration_s in pairs if met is not None]
    return sum(known) if known else None


def workout_trimp(intensity: Intensity, sex: str) -> float | None:
    """Banister TRIMP, or None when no sample has an HRr (a profile value is missing)."""
    if all(value is None for value in intensity.hrr):
        return None
    return trimp.banister_trimp(intensity.hrr, intensity.durations_s, sex)


def zone_times(intensity: Intensity, zones: ZoneModel) -> list[int] | None:
    """Time per zone; estimated zone levels are %VO2R or %HRmax already (SPEC 8.2)."""
    limits = intensity.zone_limits or list(zones.limits_pct)
    if all(level is None for level in intensity.zone_levels):
        return None
    return [
        round(seconds)
        for seconds in time_in_zones_s(intensity.zone_levels, intensity.durations_s, limits)
    ]


def calculate_workout_metrics(
    series: WorkoutSeries, facts: WorkoutFacts, athlete: Athlete, settings: AnalysisSettings
) -> WorkoutMetricsResult:
    """Intensity source, TRIMP, MET-minutes, guideline minutes, zones and performance measures."""
    series = filled_series(series)
    source = choose_source(series, facts, athlete)
    intensity = intensity_for(source, series, facts, athlete, settings)
    return WorkoutMetricsResult(
        intensity_source=source,
        trimp=workout_trimp(intensity, athlete.sex),
        met_minutes=met_minutes(intensity),
        moderate_min=intensity.minutes.moderate_min,
        vigorous_min=intensity.minutes.vigorous_min,
        time_in_zones_s=zone_times(intensity, settings.zones),
        seiler_zones_s=seiler_zone_times(intensity.hr_max_pct, intensity.durations_s),
        zone_method=intensity.zone_method,
        **efficiency_measures(series, source),
        **speed_and_power_measures(series, facts.sport_code, intensity),
    )
