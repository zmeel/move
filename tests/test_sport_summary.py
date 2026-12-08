"""Season averages per sport, checked against hand-calculated values."""

import pytest

from move.analysis.sport_summary import (
    SportTotals,
    average_distance_m,
    average_pte,
    average_speed_ms,
    average_trimp,
)

# Three walks of 4, 6 and 8 km (18 km) in 1 h, 1 h and 2 h; one walk without distance.
WALKS = SportTotals(
    person="Anna",
    sport="walking",
    workout_count=4,
    duration_s=5 * 3600.0,
    distance_m=18_000.0,
    distance_workout_count=3,
    distance_duration_s=4 * 3600.0,
    trimp_sum=150.0,
    trimp_count=2,
    pte_sum=7.5,
    pte_count=3,
)
NOTHING = SportTotals("Bert", "walking", 1, 600.0, 0.0, 0, 0.0, 0.0, 0, 0.0, 0)


def test_the_average_distance_counts_only_workouts_with_a_distance() -> None:
    assert average_distance_m(WALKS) == pytest.approx(6000.0)  # 18 km / 3
    assert average_distance_m(NOTHING) is None


def test_the_average_speed_is_total_distance_over_total_time() -> None:
    # 18 km in 4 h = 4.5 km/h = 1.25 m/s (the mean of 4, 6 and 4 km/h would be 4.67)
    assert average_speed_ms(WALKS) == pytest.approx(1.25)
    assert average_speed_ms(NOTHING) is None


def test_the_average_trimp_is_over_workouts_with_a_trimp() -> None:
    assert average_trimp(WALKS) == pytest.approx(75.0)
    assert average_trimp(NOTHING) is None


def test_the_average_pte_is_over_workouts_with_a_pte() -> None:
    assert average_pte(WALKS) == pytest.approx(2.5)  # 7.5 / 3
    assert average_pte(NOTHING) is None
