"""Combining workout values into one value per period, against hand-calculated values."""

import pytest

from move.analysis.aggregation import (
    MAXIMUM,
    MEAN,
    SUM,
    TIME_WEIGHTED_MEAN,
    WeightedValue,
    aggregate,
)

# Heart rate 120 for 1 h and 150 for 0.5 h.
RIDES = [WeightedValue(120.0, 3600.0), WeightedValue(150.0, 1800.0)]


def test_sum_mean_and_maximum() -> None:
    assert aggregate(RIDES, SUM) == pytest.approx(270.0)
    assert aggregate(RIDES, MEAN) == pytest.approx(135.0)
    assert aggregate(RIDES, MAXIMUM) == pytest.approx(150.0)


def test_the_time_weighted_mean_weighs_the_long_workout_more() -> None:
    # (120 x 3600 + 150 x 1800) / 5400 = 702000 / 5400 = 130
    assert aggregate(RIDES, TIME_WEIGHTED_MEAN) == pytest.approx(130.0)


def test_without_durations_the_weighted_mean_is_the_plain_mean() -> None:
    values = [WeightedValue(2.0, 0.0), WeightedValue(4.0, 0.0)]
    assert aggregate(values, TIME_WEIGHTED_MEAN) == pytest.approx(3.0)


def test_no_workouts_give_no_value() -> None:
    assert aggregate([], SUM) is None
