"""Derived values of a whole workout for each intensity source (SPEC 8.0), calculated by hand."""

from datetime import UTC, datetime, timedelta

import pytest

from move.analysis.workout_intensity import AnalysisSettings, Athlete, WorkoutSeries, ZoneModel
from move.analysis.workout_metrics import WorkoutFacts, calculate_workout_metrics

TEN_MINUTES = 601  # samples one second apart: 600 s of duration, the last sample counts 0 s
ATHLETE = Athlete(sex="male", weight_kg=75.0, hr_max_bpm=190, hr_rest_bpm=60, vo2max=42.0)


def series(heart_rate: float | None, speed_ms: float | None) -> WorkoutSeries:
    """Ten minutes on the flat at a constant heart rate and speed."""
    start = datetime(2024, 6, 1, 8, tzinfo=UTC)
    count = TEN_MINUTES
    return WorkoutSeries(
        timestamps=[start + timedelta(seconds=index) for index in range(count)],
        heart_rates_bpm=[heart_rate] * count,
        speeds_ms=[speed_ms] * count,
        elevations_m=[0.0] * count,
        distances_m=[(speed_ms or 0) * index for index in range(count)],
        temperatures_c=[None] * count,
        powers_w=[None] * count,
    )


def facts(
    sport: str, hr_coverage: float, duration_s: float = 600, met: float = 3.5
) -> WorkoutFacts:
    """The summary values of a workout."""
    return WorkoutFacts(
        sport_code=sport, duration_s=duration_s, hr_coverage=hr_coverage, default_met=met
    )


def test_heart_rate_workout() -> None:
    result = calculate_workout_metrics(
        series(130, None), facts("indoor_cycling", 1.0), ATHLETE, AnalysisSettings()
    )
    assert result.intensity_source == "heart_rate"
    # HRr = 70 / 130 = 0.53846; 10 x 0.53846 x 0.64 x e^(1.92 x 0.53846) = 9.690
    assert result.trimp == pytest.approx(9.690, abs=0.001)
    assert result.moderate_min == pytest.approx(10.0) and result.vigorous_min == 0.0  # 68 % HRmax
    assert result.time_in_zones_s == [0, 0, 600, 0, 0, 0]  # zone 2 = 114-133 bpm
    assert result.seiler_zones_s == [600, 0, 0]  # 130 / 190 = 68 % HRmax: low
    assert result.zone_method == "hr_max"
    # VO2 = 3.5 + 0.53846 x 38.5 = 24.23 -> 6.923 MET for 10 minutes
    assert result.met_minutes == pytest.approx(69.23, abs=0.01)


def test_walk_without_heart_rate_uses_the_speed_model() -> None:
    athlete = Athlete(sex="male", weight_kg=75.0, hr_max_bpm=190, hr_rest_bpm=60, vo2max=45.0)
    result = calculate_workout_metrics(
        series(None, 1.5), facts("walking", 0.0), athlete, AnalysisSettings()
    )
    assert result.intensity_source == "speed_model"
    # VO2 = 0.1 x 90 + 3.5 = 12.5 -> 3.571 MET (moderate); %VO2R = 9 / 41.5 = 0.2169
    assert result.moderate_min == pytest.approx(10.0)
    assert result.trimp == pytest.approx(10 * 0.216867 * 0.64 * 1.516462, abs=0.001)
    # HR equivalent = 60 + 0.2169 x 130 = 88.2 bpm = 46.4 % HRmax: below zone 1 (50 %)
    assert result.time_in_zones_s == [600, 0, 0, 0, 0, 0]
    assert result.seiler_zones_s == [600, 0, 0]
    assert result.flat_speed_ms == pytest.approx(1.5)


def estimated_walk_zones(method: str) -> list[int] | None:
    """Zone times of the 1.5 m/s walk with zones from 40 % (zone 1) and 50 % (zone 2)."""
    athlete = Athlete(sex="male", weight_kg=75.0, hr_max_bpm=190, hr_rest_bpm=60, vo2max=45.0)
    zones = ZoneModel(method=method, limits_pct=(40.0, 50.0, 60.0, 70.0, 80.0, 100.0))
    walk = series(None, 1.5)
    settings = AnalysisSettings(zones=zones)
    return calculate_workout_metrics(walk, facts("walking", 0.0), athlete, settings).time_in_zones_s


def test_estimated_zones_use_vo2_reserve_for_karvonen_and_hr_equivalent_for_hr_max() -> None:
    assert estimated_walk_zones("karvonen") == [600, 0, 0, 0, 0, 0]  # 21.7 % VO2R < 40 %
    assert estimated_walk_zones("hr_max") == [0, 600, 0, 0, 0, 0]  # 46.4 % HRmax: zone 1


def test_strength_training_uses_the_met_table() -> None:
    workout = WorkoutSeries([], [], [], [], [], [], [])
    result = calculate_workout_metrics(
        workout, facts("weight_training", 0.0, 2700), ATHLETE, AnalysisSettings()
    )
    assert result.intensity_source == "met_table"
    # HRr = (3.5 - 1) / (12 - 1) = 0.22727; 45 x 0.22727 x 0.64 x e^0.43636 = 10.126
    assert result.trimp == pytest.approx(10.126, abs=0.001)
    assert result.met_minutes == pytest.approx(157.5) and result.moderate_min == pytest.approx(45.0)
    assert result.time_in_zones_s is None


def test_cycling_without_body_weight_falls_back_to_the_met_table() -> None:
    athlete = Athlete(sex="female", weight_kg=None, hr_max_bpm=180, hr_rest_bpm=None, vo2max=None)
    result = calculate_workout_metrics(
        series(None, 5.0), facts("cycling", 0.0, met=6.8), athlete, AnalysisSettings()
    )
    assert result.intensity_source == "met_table"
    assert result.trimp is None  # no VO2max: no TRIMP
    assert result.vigorous_min == pytest.approx(10.0)  # 6.8 MET


def test_cycling_with_weight_estimates_power() -> None:
    result = calculate_workout_metrics(
        series(None, 5.0), facts("cycling", 0.0), ATHLETE, AnalysisSettings()
    )
    assert result.intensity_source == "speed_model"
    assert result.estimated_power_w == pytest.approx(66.771, abs=0.001)  # as in test_speed_model


def test_missing_resting_heart_rate_gives_zones_but_no_trimp() -> None:
    athlete = Athlete(sex="male", weight_kg=75.0, hr_max_bpm=190, hr_rest_bpm=None, vo2max=42.0)
    result = calculate_workout_metrics(
        series(130, None), facts("indoor_cycling", 1.0), athlete, AnalysisSettings()
    )
    assert result.trimp is None and result.time_in_zones_s == [0, 0, 600, 0, 0, 0]


def test_karvonen_without_resting_heart_rate_says_it_used_hr_max() -> None:
    settings = AnalysisSettings(zones=ZoneModel(method="karvonen"))
    without_rest = Athlete(sex="male", weight_kg=75.0, hr_max_bpm=190, hr_rest_bpm=None, vo2max=42)
    workout, sport = series(130, None), facts("indoor_cycling", 1.0)
    assert calculate_workout_metrics(workout, sport, without_rest, settings).zone_method == "hr_max"
    assert calculate_workout_metrics(workout, sport, ATHLETE, settings).zone_method == "karvonen"
