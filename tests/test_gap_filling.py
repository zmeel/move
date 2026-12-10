"""Filling short gaps in sample columns (Ambit3 writes speed and distance in turns)."""

from datetime import UTC, datetime, timedelta

import pytest

from move.analysis.gap_filling import held_forward, interpolated
from move.analysis.workout_intensity import AnalysisSettings, Athlete, WorkoutSeries
from move.analysis.workout_metrics import WorkoutFacts, calculate_workout_metrics

START = datetime(2021, 5, 1, 9, tzinfo=UTC)


def at(*seconds: float) -> list[datetime]:
    """Timestamps at these seconds after the start."""
    return [START + timedelta(seconds=second) for second in seconds]


def test_a_speed_is_held_for_at_most_ten_seconds() -> None:
    speeds = [1.0, None, 2.0, None, None, None]
    # 3 s after 1.0; then 3 s, 9 s and 24 s after 2.0
    assert held_forward(at(0, 3, 6, 9, 15, 30), speeds) == [1.0, 1.0, 2.0, 2.0, 2.0, None]


def test_nothing_is_held_before_the_first_value() -> None:
    assert held_forward(at(0, 3), [None, 1.0]) == [None, 1.0]


def test_distance_is_interpolated_between_known_neighbours() -> None:
    # 0 m at 0 s and 9 m at 9 s: 3 m at 3 s, 6 m at 6 s
    assert interpolated(at(0, 3, 6, 9), [0.0, None, None, 9.0]) == [0.0, 3.0, 6.0, 9.0]


def test_gaps_longer_than_the_window_and_open_ends_stay_empty() -> None:
    assert interpolated(at(0, 20, 40), [0.0, None, 40.0]) == [0.0, None, 40.0]
    assert interpolated(at(0, 3, 6), [None, 3.0, None]) == [None, 3.0, None]


def ambit_walk() -> WorkoutSeries:
    """Ten minutes at 1.5 m/s, 3 s apart; speed only in every other record."""
    count = 201
    return WorkoutSeries(
        timestamps=at(*(3 * index for index in range(count))),
        heart_rates_bpm=[None] * count,
        speeds_ms=[1.5 if index % 2 == 0 else None for index in range(count)],
        elevations_m=[0.0] * count,
        distances_m=[4.5 * index if index % 2 else None for index in range(count)],
        temperatures_c=[None] * count,
        powers_w=[None] * count,
    )


def test_a_walk_with_speed_in_turns_uses_the_speed_model() -> None:
    athlete = Athlete(sex="male", weight_kg=75.0, hr_max_bpm=190, hr_rest_bpm=60, vo2max=45.0)
    facts = WorkoutFacts(sport_code="walking", duration_s=600, hr_coverage=0.0, default_met=3.5)
    result = calculate_workout_metrics(ambit_walk(), facts, athlete, AnalysisSettings())
    assert result.intensity_source == "speed_model"
    # VO2 = 0.1 x 90 + 3.5 = 12.5 ml/kg/min -> 3.571 MET over 10 minutes
    assert result.met_minutes == pytest.approx(35.71, abs=0.01)
