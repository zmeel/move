"""Workout list filters from the URL: local dates, safe defaults and links."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from move.web.workout_filters import list_url, parse_workout_filter, sort_url

AMSTERDAM = ZoneInfo("Europe/Amsterdam")


def test_period_is_converted_from_local_days_to_utc() -> None:
    workout_filter = parse_workout_filter(
        {"from": "2024-07-01", "to": "2024-07-31"}, AMSTERDAM, None
    )
    # Summer time is UTC+2: local midnight is 22:00 UTC the day before.
    assert workout_filter.start_from == datetime(2024, 6, 30, 22, 0, tzinfo=UTC)
    assert workout_filter.start_before == datetime(2024, 7, 31, 22, 0, tzinfo=UTC)


def test_invalid_values_fall_back_to_defaults() -> None:
    parameters = {"account": "x", "from": "31-12-2024", "sort": "drop table", "page": "-3"}
    workout_filter = parse_workout_filter(parameters, AMSTERDAM, None)
    assert workout_filter.account_id is None and workout_filter.start_from is None
    assert (workout_filter.sort, workout_filter.descending, workout_filter.page) == (
        "date",
        True,
        1,
    )


def test_superscript_digits_are_not_a_page_number() -> None:
    assert parse_workout_filter({"page": "²", "account": "³"}, AMSTERDAM, None).page == 1


def test_links_keep_the_filters() -> None:
    parameters = {"sport": "walking", "page": "3"}
    assert list_url(parameters, page=4) == "/workouts?sport=walking&page=4"
    assert (
        sort_url(parameters, "distance")
        == "/workouts?sport=walking&sort=distance&order=desc&page=1"
    )
    current = {"sort": "distance", "order": "desc"}
    assert "order=asc" in sort_url(current, "distance")
