"""Heart rate of two riders on one time grid, with hand-calculated values."""

import pytest

from move.analysis import heart_rate_comparison as compare


def test_grid_averages_per_slot_and_none_for_empty_slots() -> None:
    offsets = [0, 2, 5, 16, 30]
    heart_rates = [100, 110, 120, None, 200]
    assert compare.grid_averages(offsets, heart_rates, 5, 4) == [105.0, 120.0, None, None]


def test_relative_heart_rate_is_a_percentage_of_hr_max() -> None:
    assert compare.percent_of_max([95.0, None], 190) == [50.0, None]


def test_drift_compares_the_second_half_with_the_first() -> None:
    offsets = [0, 10, 20, 30]
    assert compare.heart_rate_drift_pct(offsets, [140, 140, 154, 154], 40) == pytest.approx(10.0)
    assert compare.heart_rate_drift_pct(offsets, [None, None, 150, 150], 40) is None


def test_best_window_needs_heart_rate_in_most_of_the_window() -> None:
    values = [100.0, 120.0, 140.0, None, None, 90.0]
    assert compare.best_window_mean(values, 2) == 130.0  # (120 + 140) / 2
    assert compare.best_window_mean([None, None, 150.0], 2) is None  # 1 of 2 is below 80 %


def test_paired_values_keep_slots_where_both_have_heart_rate() -> None:
    assert compare.paired_values([1.0, None, 3.0], [4.0, 5.0, None]) == ([1.0], [4.0])
