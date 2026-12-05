"""TRIMP (SPEC 8.3) and the activity guideline (SPEC 8.4), with values calculated by hand."""

from datetime import date

import pytest

from move.analysis.guideline import (
    GuidelineDay,
    guideline_weeks,
    minutes_by_heart_rate,
    minutes_by_met,
)
from move.analysis.trimp import (
    banister_trimp,
    heart_rate_reserve_fraction,
    met_table_hrr,
    trimp_per_minute,
)


def test_heart_rate_reserve_fraction() -> None:
    assert heart_rate_reserve_fraction(130, 60, 190) == pytest.approx(70 / 130)
    assert heart_rate_reserve_fraction(50, 60, 190) == 0.0


def test_trimp_weighting_for_men_and_women() -> None:
    assert trimp_per_minute(0.5, "male") == pytest.approx(0.32 * 2.611696, abs=1e-6)  # e^0.96
    assert trimp_per_minute(0.5, "female") == pytest.approx(
        0.43 * 2.304814, abs=1e-6
    )  # e^0.835 = e^0.8 x e^0.035


def test_banister_trimp_sums_over_the_samples() -> None:
    # 30 minutes at HRr 0.5 for a man: 30 x 0.835743 = 25.07; samples without HRr add nothing
    hrr = [0.5] * 30 + [None]
    assert banister_trimp(hrr, [60.0] * 31, "male") == pytest.approx(25.0723, abs=1e-4)


def test_met_table_hrr() -> None:
    assert met_table_hrr(7.0, 42.0) == pytest.approx(6 / 11)  # (7 - 1) / (12 - 1)
    assert met_table_hrr(0.5, 42.0) == 0.0


def test_minutes_by_heart_rate_use_64_and_77_percent() -> None:
    minutes = minutes_by_heart_rate([127, 128, 153, 154, None], [60.0] * 5, 200)
    assert (minutes.moderate_min, minutes.vigorous_min) == (2.0, 1.0)  # 64 %, 76.5 % | 77 %


def test_minutes_by_met_use_3_and_6_met() -> None:
    minutes = minutes_by_met([2.9, 3.0, 5.9, 6.0, None], [60.0] * 5)
    assert (minutes.moderate_min, minutes.vigorous_min) == (2.0, 1.0)


def test_guideline_weeks_count_vigorous_double_and_strength_days() -> None:
    days = [
        GuidelineDay(date(2024, 6, 3), 100, 0, False),
        GuidelineDay(date(2024, 6, 4), 0, 0, True),
        GuidelineDay(date(2024, 6, 4), 0, 0, True),  # the same day counts once
        GuidelineDay(date(2024, 6, 5), 0, 30, False),
        GuidelineDay(date(2024, 6, 13), 0, 0, True),
    ]
    first, second = guideline_weeks(days, date(2024, 6, 3), date(2024, 6, 16))
    assert first.moderate_equivalent_min == 160 and first.aerobic_met  # 100 + 2 x 30
    assert first.strength_days == 1 and not first.strength_met
    assert second.week_start == date(2024, 6, 10) and not second.aerobic_met
