"""The yearly competition: running hours per day, per person and per sport (hand-computed)."""

from datetime import date

from move.analysis.competition import (
    SportDay,
    competition_lines,
    days_shown,
    running_hours,
    standings,
)
from move.web.competition_page import POINT_RADIUS_PX, rising_points

JAN_1, JAN_2, JAN_3 = date(2026, 1, 1), date(2026, 1, 2), date(2026, 1, 3)


def test_days_run_to_today_in_the_current_year_and_to_new_years_eve_before() -> None:
    assert days_shown(2026, JAN_3) == [JAN_1, JAN_2, JAN_3]
    assert len(days_shown(2025, JAN_3)) == 365
    assert len(days_shown(2024, JAN_3)) == 366  # leap year
    assert days_shown(2027, JAN_3) == []


def test_running_hours_add_up_and_stay_flat_on_days_without_sport() -> None:
    # 3600 s on 1 Jan, nothing on 2 Jan, 1800 s on 3 Jan: 1.0, 1.0, 1.5 hours
    hours = running_hours({JAN_1: 3600.0, JAN_3: 1800.0}, [JAN_1, JAN_2, JAN_3])
    assert hours == [1.0, 1.0, 1.5]


def test_total_is_the_sum_of_the_sports_and_two_workouts_on_one_day_add_up() -> None:
    sport_days = [
        SportDay("anna", "walking", JAN_1, 3600.0),
        SportDay("anna", "cycling", JAN_2, 1800.0),
        SportDay("anna", "cycling", JAN_2, 1800.0),
    ]
    lines = competition_lines(["anna", "bob"], sport_days, [JAN_1, JAN_2])
    assert lines["anna"].total_hours == [1.0, 2.0]
    assert lines["anna"].hours_by_sport == {"walking": [1.0, 1.0], "cycling": [0.0, 1.0]}
    assert lines["bob"].total_hours == [0.0, 0.0] and lines["bob"].hours_by_sport == {}


def test_standings_put_the_most_hours_first() -> None:
    sport_days = [
        SportDay("anna", "walking", JAN_1, 3600.0),
        SportDay("bob", "pilates", JAN_1, 7200.0),
    ]
    lines = competition_lines(["anna", "bob", "carla"], sport_days, [JAN_1])
    assert standings(lines) == [("bob", 2.0), ("anna", 1.0), ("carla", 0.0)]


def test_points_mark_the_days_with_sport() -> None:
    assert rising_points([0.0, 1.0, 1.0, 1.5]) == [0, POINT_RADIUS_PX, 0, POINT_RADIUS_PX]
    assert rising_points([]) == []
