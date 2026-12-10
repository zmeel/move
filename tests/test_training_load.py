"""ATL, CTL, TSB and ACWR (SPEC 8.3), and the three-zone model (SPEC 8.2), calculated by hand."""

from datetime import date

import pytest

from move.analysis.three_zone import (
    HIGH_INTENSITY,
    MIXED,
    NO_DATA,
    POLARIZED,
    PYRAMIDAL,
    THRESHOLD,
    ThreeZones,
    classify_distribution,
    polarization_index,
    seiler_zone_times,
    three_zones,
)
from move.analysis.training_load import (
    acute_chronic_ratio,
    daily_loads,
    exponential_average,
    fitness_fatigue_form,
)

DAY_1 = date(2024, 6, 1)


def test_daily_loads_add_up_per_day_and_fill_rest_days() -> None:
    loads = [(DAY_1, 50.0), (DAY_1, 50.0), (date(2024, 6, 3), 30.0)]
    assert daily_loads(loads, DAY_1, date(2024, 6, 4)) == [100.0, 0.0, 30.0, 0.0]


def test_exponential_average() -> None:
    # 100 / 7 = 14.2857; then 14.2857 - 14.2857 / 7 = 12.2449
    assert exponential_average([100.0, 0.0], 7) == pytest.approx([14.2857, 12.2449], abs=1e-4)


def test_form_is_fitness_minus_fatigue_of_the_day_before() -> None:
    first, second = fitness_fatigue_form([100.0, 0.0], DAY_1)
    assert first.fitness == pytest.approx(100 / 42) and first.form == 0.0
    assert second.form == pytest.approx(100 / 42 - 100 / 7)  # -11.905


def test_acute_chronic_ratio() -> None:
    assert acute_chronic_ratio([10.0] * 28)[26:] == [None, 1.0]
    assert acute_chronic_ratio([0.0] * 21 + [40.0] * 7)[-1] == pytest.approx(4.0)  # 40 / 10
    assert acute_chronic_ratio([0.0] * 28)[-1] is None


def test_seiler_zones_split_at_82_and_87_percent_of_hr_max() -> None:
    hr_max_pct = [70.0, 81.9, 82.0, 86.9, 87.0, 105.0, None]
    assert seiler_zone_times(hr_max_pct, [10.0] * 7) == [20, 20, 20]  # None does not count
    assert seiler_zone_times([None, None], [10.0, 10.0]) is None


def test_three_zones_are_shares_of_the_seiler_times() -> None:
    zones = three_zones([2400, 150, 450])
    assert (zones.low, zones.threshold, zones.high) == pytest.approx((0.8, 0.05, 0.15))
    assert three_zones([0, 0, 0]) is None


def test_polarization_index() -> None:
    assert polarization_index(ThreeZones(0.8, 0.05, 0.15)) == pytest.approx(2.3802, abs=1e-4)
    # an empty threshold zone counts as 1 %: log10(0.8 / 0.01 x 0.2 x 100) = log10(1600)
    assert polarization_index(ThreeZones(0.8, 0.0, 0.2)) == pytest.approx(3.2041, abs=1e-4)


@pytest.mark.parametrize(
    ("zones", "expected"),
    [
        (ThreeZones(0.8, 0.05, 0.15), POLARIZED),
        (ThreeZones(0.7, 0.2, 0.1), PYRAMIDAL),
        # Z3 > Z2, so not pyramidal; PI = log10(0.5 / 0.2 x 0.3 x 100) = log10(75) = 1.88 <= 2
        (ThreeZones(0.5, 0.2, 0.3), MIXED),
        (ThreeZones(0.3, 0.5, 0.2), THRESHOLD),
        (ThreeZones(0.3, 0.1, 0.6), HIGH_INTENSITY),
        (None, NO_DATA),
    ],
)
def test_classify_distribution(zones: ThreeZones | None, expected: str) -> None:
    assert classify_distribution(zones) == expected
