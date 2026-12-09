"""The Verkennen tab: series together or per person, sports, periods and correlation."""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest

from move.db.queries.explore_data import VALUE_KEYS, ExploreWorkout
from move.db.queries.people import Person
from move.web.analyses.explore_groups import TOGETHER_LABEL, ExploreInputs
from move.web.analyses.explore_request import scatter_choice, time_choice
from move.web.analyses.explore_tab import build_explore, period_starts

AMSTERDAM = ZoneInfo("Europe/Amsterdam")
PEOPLE = [Person(None, "Anna", frozenset({1})), Person(7, "Bert", frozenset({2}))]
SPORTS = {"walking", "cycling"}


def workout(id_: int, day: date, owner: int | None, sport: str, **values: float) -> ExploreWorkout:
    """A workout at 08:00 UTC with the given SI values; all other values are missing."""
    start = datetime(day.year, day.month, day.day, 8, tzinfo=UTC)
    return ExploreWorkout(
        id_, start, day, owner, sport, {key: values.get(key) for key in VALUE_KEYS}
    )


# Week of 2 March: Anna walks 1 h / 5 km at 120 bpm and 0.5 h / 3 km at 150 bpm; Bert rides
# 2 h / 50 km at 130 bpm. Week of 9 March: Bert walks 1 h / 6 km without heart rate.
WORKOUTS = [
    workout(
        1, date(2026, 3, 2), None, "walking", duration_s=3600, distance_m=5000, avg_hr=120, trimp=50
    ),
    workout(
        2, date(2026, 3, 4), None, "walking", duration_s=1800, distance_m=3000, avg_hr=150, trimp=40
    ),
    workout(
        3, date(2026, 3, 5), 7, "cycling", duration_s=7200, distance_m=50000, avg_hr=130, trimp=120
    ),
    workout(4, date(2026, 3, 10), 7, "walking", duration_s=3600, distance_m=6000),
]
INPUTS = ExploreInputs(WORKOUTS, PEOPLE, date(2026, 3, 2), date(2026, 3, 15), AMSTERDAM)


def explore(parameters: dict[str, str]) -> dict:
    """Both charts for these URL parameters."""
    return build_explore(
        INPUTS, time_choice(parameters, SPORTS), scatter_choice(parameters, SPORTS)
    )


def test_the_default_is_hours_per_week_of_everyone_together() -> None:
    time = explore({})["time"]
    (series,) = time["chart"]["datasets"]
    assert series["label"] == TOGETHER_LABEL
    assert time["chart"]["labels"] == ["2 mrt 2026", "9 mrt 2026"]
    assert series["data"] == [3.5, 1.0]  # 1 + 0.5 + 2 h, then 1 h
    assert time["note"] == "Per periode opgeteld." and time["chart"]["kind"] == "bar"


def test_apart_gives_a_series_per_person_and_a_sport_filters() -> None:
    data = explore({"time_people": "apart", "time_y": "distance_m", "time_sport": "walking"})
    anna, bert = data["time"]["chart"]["datasets"]
    assert (anna["label"], anna["data"]) == ("Anna", [8.0, 0.0])
    assert (bert["label"], bert["data"]) == ("Bert", [0.0, 6.0])


def test_heart_rate_per_week_is_weighted_by_duration_and_counts_missing_values() -> None:
    time = explore({"time_y": "avg_hr", "time_people": "apart"})["time"]
    anna, bert = time["chart"]["datasets"]
    # Anna: (120 x 1 h + 150 x 0.5 h) / 1.5 h = 130 bpm; no workout in week 2.
    assert anna["data"] == [130.0, None]
    assert bert["data"] == [130.0, None]
    assert time["missing"] == 1 and time["chart"]["kind"] == "line"


def test_per_workout_points_run_over_time_and_open_the_workout() -> None:
    chart = explore({"time_per": "workout", "time_y": "trimp"})["time"]["chart"]
    (series,) = chart["datasets"]
    assert chart["x_dates"] and [point["y"] for point in series["data"]] == [50.0, 40.0, 120.0]
    assert series["data"][0]["x"] == 1_772_438_400_000  # 2 March 2026 08:00 UTC
    assert series["links"] == ["/workouts/1", "/workouts/2", "/workouts/3"]
    assert series["hollow"]  # open circles: a point behind another stays visible


def test_scatter_plots_y_against_x_with_the_correlation() -> None:
    scatter = explore({"scatter_x": "duration_s", "scatter_y": "trimp"})["scatter"]
    (series,) = scatter["chart"]["datasets"]
    assert series["data"] == [{"x": 1.0, "y": 50.0}, {"x": 0.5, "y": 40.0}, {"x": 2.0, "y": 120.0}]
    assert scatter["chart"]["x_title"] == "Duur (u)" and series["hollow"]
    (row,) = scatter["correlations"]
    # Means 7/6 h and 70; sum dx*dy = 65, sum dx^2 = 7/6, sum dy^2 = 3800:
    # r = 65 / sqrt(7/6 x 3800) = 65 / 66.58 = 0.976
    assert row["count"] == 3 and row["r"] == pytest.approx(0.976, abs=0.001)
    assert scatter["missing"] == 1  # the walk without TRIMP


def test_unknown_choices_fall_back_to_the_defaults() -> None:
    choice = time_choice({"time_y": "password", "time_per": "decade", "time_sport": "x"}, SPORTS)
    assert (choice.y.key, choice.grouping, choice.sport, choice.together) == (
        "duration_s",
        "week",
        None,
        True,
    )


def test_period_starts_cover_months_across_the_new_year() -> None:
    starts = period_starts(date(2025, 11, 20), date(2026, 1, 5), "month")
    assert starts == [date(2025, 11, 1), date(2025, 12, 1), date(2026, 1, 1)]
