"""Scoreboard figures of the competition, with hand-calculated values."""

from datetime import date, timedelta

import pytest

from move.analysis import competition_stats as stats

DAYS = [date(2026, 1, 1) + timedelta(days=offset) for offset in range(5)]
RUNNING = [1.0, 1.0, 2.5, 2.5, 4.0]  # sport on 1, 3 and 5 January


def test_hours_since_a_day_subtract_the_total_of_the_day_before() -> None:
    assert stats.hours_since(RUNNING, DAYS, date(2026, 1, 3)) == 3.0  # 4.0 − 1.0
    assert stats.hours_since(RUNNING, DAYS, date(2025, 12, 29)) == 4.0
    assert stats.hours_since([], [], date(2026, 1, 3)) == 0.0


def test_active_days_are_the_days_the_total_went_up() -> None:
    assert stats.active_days(RUNNING) == 3
    assert stats.active_days([0.0, 0.0]) == 0


def test_average_per_week_and_projection_follow_the_pace_so_far() -> None:
    assert stats.average_hours_per_week(4.0, 5) == pytest.approx(5.6)  # 4 / 5 × 7
    assert stats.projected_hours(4.0, 5, 365) == pytest.approx(292.0)  # 4 / 5 × 365
    assert stats.average_hours_per_week(4.0, 0) == 0.0


def test_catching_up_spreads_the_gap_over_the_days_left() -> None:
    assert stats.catch_up_hours_per_day(25.0, 25) == 1.0
    assert stats.catch_up_hours_per_day(25.0, 0) is None


def test_lead_is_the_difference_per_day_and_counts_the_days_ahead() -> None:
    lead = stats.lead_hours([1.0, 1.0, 3.0], [0.0, 2.0, 3.0])
    assert lead == [1.0, -1.0, 0.0]
    assert stats.days_ahead(lead) == 1
