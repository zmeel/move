"""Speed model (SPEC 8.0.1) and smoothing, with values calculated by hand."""

from datetime import UTC, datetime, timedelta

import pytest

from move.analysis import smoothing
from move.analysis.speed_model import (
    CyclingModel,
    air_density,
    cycling_power_w,
    cycling_vo2,
    flat_walking_speed_ms,
    met_from_vo2,
    vo2_reserve_fraction,
    walking_vo2,
)

START = datetime(2024, 6, 1, 8, tzinfo=UTC)


def seconds(count: int) -> list[datetime]:
    """Timestamps one second apart."""
    return [START + timedelta(seconds=index) for index in range(count)]


def test_walking_vo2_follows_the_acsm_equation() -> None:
    # 1.5 m/s = 90 m/min: 0.1 x 90 + 1.8 x 90 x 0.05 + 3.5 = 9 + 8.1 + 3.5
    assert walking_vo2(1.5, 0.05) == pytest.approx(20.6)
    assert walking_vo2(1.5, -0.10) == pytest.approx(12.5)  # downhill counts as flat


def test_flat_walking_speed_has_the_same_oxygen_uptake() -> None:
    assert flat_walking_speed_ms(1.5, 0.05) == pytest.approx(1.5 * 1.9)  # 1 + 18 x 0.05
    assert walking_vo2(flat_walking_speed_ms(1.5, 0.05), 0) == pytest.approx(walking_vo2(1.5, 0.05))


def test_air_density_from_temperature_and_height() -> None:
    assert air_density(None, 500) == 1.225
    assert air_density(15, 0) == pytest.approx(101_325 / (287.05 * 288.15), abs=1e-5)  # 1.2250
    assert air_density(15, 1000) == pytest.approx(1.0866, abs=1e-4)  # p = 89 874 Pa


def test_cycling_power_on_the_flat_and_uphill() -> None:
    # flat, 5 m/s, 75 + 15 kg: (90 x 9.81 x 0.006 + 0.5 x 1.225 x 0.5 x 25) x 5 / 0.97
    assert cycling_power_w(5, 0, 90, 1.225, CyclingModel()) == pytest.approx(66.771, abs=0.001)
    # 5 % uphill: 882.9 x (0.006 x cos + sin) = 49.381 N, + 7.656 N drag -> 294.0 W
    assert cycling_power_w(5, 0.05, 90, 1.225, CyclingModel()) == pytest.approx(294.0, abs=0.1)
    assert cycling_power_w(10, -0.10, 90, 1.225, CyclingModel()) == 0.0  # coasting downhill


def test_cycling_vo2_met_and_reserve() -> None:
    assert cycling_vo2(66.7714, 75) == pytest.approx(16.615, abs=0.001)  # 10.8 x P / 75 + 7
    assert met_from_vo2(20.6) == pytest.approx(5.8857, abs=1e-4)
    assert vo2_reserve_fraction(20.6, 45) == pytest.approx(17.1 / 41.5)
    assert (vo2_reserve_fraction(3.0, 45), vo2_reserve_fraction(60, 45)) == (0.0, 1.0)


def test_rolling_mean_uses_the_last_thirty_seconds() -> None:
    values = [0.0] * 31 + [62.0]
    means = smoothing.rolling_mean(seconds(32), values)
    assert means[30] == 0.0
    assert means[31] == pytest.approx(62 / 31)  # samples 1..31 lie within 30 s
    assert smoothing.rolling_mean(seconds(2), [None, None]) == [None, None]


def test_grade_over_the_window_and_its_limits() -> None:
    distances = [index * 2.0 for index in range(40)]
    elevations = [index * 0.1 for index in range(40)]  # 0.1 m up per 2 m: 5 %
    grades = smoothing.rolling_grades(seconds(40), distances, elevations)
    assert grades[0] == 0.0  # no distance covered yet
    assert grades[39] == pytest.approx(0.05)
    assert smoothing.grade(50, 100) == 0.30  # limited to 30 %
