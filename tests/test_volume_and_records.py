"""Volume and streaks (SPEC 8.1), records (8.6), performance (8.5) and statistics, by hand."""

from datetime import date

import pytest

from move.analysis.performance import (
    aerobic_decoupling_pct,
    best_average_power_w,
    efficiency_factor,
)
from move.analysis.records import RecordCandidate, records_per_sport
from move.analysis.statistics import linear_trend_per_day, pearson_correlation
from move.analysis.volume import (
    MONTH,
    WEEK,
    YEAR,
    WorkoutVolume,
    active_days_per_week,
    longest_streak,
    minutes_per_day,
    period_start,
    volume_per_period,
)

WEDNESDAY = date(2024, 6, 5)


def test_period_start() -> None:
    assert period_start(WEDNESDAY, WEEK) == date(2024, 6, 3)
    assert period_start(WEDNESDAY, MONTH) == date(2024, 6, 1)
    assert period_start(WEDNESDAY, YEAR) == date(2024, 1, 1)


def test_volume_per_week_and_sport() -> None:
    workouts = [
        WorkoutVolume(date(2024, 6, 3), "walking", 3600, 5000, 20),
        WorkoutVolume(date(2024, 6, 9), "walking", 1800, None, None),
        WorkoutVolume(date(2024, 6, 10), "walking", 600, 1000, 5),
    ]
    first, second = volume_per_period(workouts, WEEK)
    assert (first.sessions, first.duration_s, first.distance_m, first.ascent_m) == (
        2,
        5400,
        5000,
        20,
    )
    assert second.period_start == date(2024, 6, 10)
    assert minutes_per_day(workouts)[date(2024, 6, 3)] == 60


def test_active_days_and_longest_streak() -> None:
    days = [date(2024, 6, day) for day in (1, 2, 3, 3, 5, 6)]
    assert active_days_per_week(days) == {date(2024, 5, 27): 2, date(2024, 6, 3): 3}
    streak = longest_streak(days)
    assert (streak.first_day, streak.length_days) == (date(2024, 6, 1), 3)
    assert longest_streak([]) is None


def test_efficiency_factor_and_decoupling() -> None:
    # (2 x 10 + 3 x 30) / (100 x 10 + 150 x 30) = 110 / 5500 = 0.02; no output, standing: out
    assert efficiency_factor(
        [2.0, 3.0, None, 0.0], [100, 150, 120, 90], [10.0, 30.0, 10.0, 0.0]
    ) == pytest.approx(0.02)
    speeds, heart_rates = [3.0] * 40, [120] * 20 + [126] * 20
    # EF 3/120 = 0.025, then 3/126 = 0.0238: (0.025 - 0.0238) / 0.025 = 4.76 %
    assert aerobic_decoupling_pct(speeds, heart_rates, [60.0] * 40) == pytest.approx(
        4.7619, abs=1e-4
    )
    assert aerobic_decoupling_pct(speeds, heart_rates, [30.0] * 40) is None  # 20 minutes


def test_best_average_power() -> None:
    powers = [100.0] * 100 + [400.0] * 100 + [100.0] * 200
    assert best_average_power_w(powers, [1.0] * 400, 300) == pytest.approx(200.0)  # 60 kJ / 300 s
    assert best_average_power_w(powers, [1.0] * 400, 100) == pytest.approx(400.0)
    assert best_average_power_w(powers, [1.0] * 400, 401) is None


def test_records_ignore_short_speed_and_keep_the_earliest_tie() -> None:
    candidates = [
        RecordCandidate(1, "walking", 5000, 3600, 30, 1.4),
        RecordCandidate(2, "walking", 800, 300, 0, 2.5),  # too short for a speed record
        RecordCandidate(3, "walking", 5000, 1800, 10, 1.6, {300: 210.0}),
    ]
    walking = records_per_sport(candidates)["walking"]
    assert walking["distance_m"].workout_id == 1 and walking["avg_speed_ms"].workout_id == 3
    assert walking["power_5min_w"].value == 210.0 and "ascent_m" in walking


def test_pearson_correlation_and_trend() -> None:
    assert pearson_correlation([1, 2, 3], [2, 4, 6]) == pytest.approx(1.0)
    assert pearson_correlation([1, 2, 3, 4], [1, 3, 2, 4]) == pytest.approx(0.8)  # 4 / sqrt(5 x 5)
    assert pearson_correlation([1, 2], [1, 2]) is None
    assert pearson_correlation([1, 1, 1], [1, 2, 3]) is None
    assert linear_trend_per_day([0, 10, 20], [40, 41, 42]) == pytest.approx(0.1)
