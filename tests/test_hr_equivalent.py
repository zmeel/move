"""The heart rate equivalent of an estimated VO2, calculated by hand."""

import pytest

from move.analysis.estimated_intensity import zone_levels_of
from move.analysis.hr_equivalent import (
    estimated_hr_max_pct,
    hr_max_pct_from_reserve,
    hr_max_pct_from_vo2max_fraction,
)


def test_reserve_to_percent_of_hr_max() -> None:
    # HR = 60 + 0.5 x (180 - 60) = 120 bpm = 66.67 % of 180
    assert hr_max_pct_from_reserve(0.5, 60, 180) == pytest.approx(66.667, abs=0.001)


def test_swain_regression_without_resting_heart_rate() -> None:
    assert hr_max_pct_from_vo2max_fraction(0.5) == pytest.approx(69.0)  # 0.64 x 50 + 37
    assert hr_max_pct_from_vo2max_fraction(1.2) == pytest.approx(101.0)  # %VO2max capped at 100


def test_estimated_hr_max_pct_from_vo2() -> None:
    vo2 = 3.5 + 0.5 * (45 - 3.5)  # 24.25 ml/kg/min: 50 % VO2R, 53.9 % VO2max
    assert estimated_hr_max_pct(vo2, 45, 60, 180) == pytest.approx(66.667, abs=0.001)
    assert estimated_hr_max_pct(vo2, 45, None, 180) == pytest.approx(71.49, abs=0.01)
    assert estimated_hr_max_pct(None, 45, 60, 180) is None
    assert estimated_hr_max_pct(vo2, None, 60, 180) is None


def test_zone_levels_follow_the_zone_model() -> None:
    assert zone_levels_of([0.5, None], [66.7, None], "karvonen") == [50.0, None]
    assert zone_levels_of([0.5, None], [66.7, None], "hr_max") == [66.7, None]
