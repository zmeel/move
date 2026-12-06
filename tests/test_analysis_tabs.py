"""The tab builders of the analyses screen, on hand-made workouts (no database)."""

from datetime import UTC, date, datetime

import pytest

from move.web.analyses import guideline_tab, intensity_tab, load_tab, records_tab, volume_tab
from move.web.analyses.counts import source_counts
from move.web.analyses.request import parse_analysis_request
from tests.analysis_helpers import ZONE, tab_inputs, workout

MARCH = {"from": "2026-03-02", "to": "2026-03-08"}  # Monday to Sunday


def test_request_defaults_to_volume_per_month_over_the_last_365_days() -> None:
    request = parse_analysis_request({"tab": "nonsense"}, ZONE, date(2026, 12, 5), None)
    assert (request.tab, request.grouping) == ("volume", "month")
    assert request.first_day == date(2025, 12, 6) and request.last_day == date(2026, 12, 5)


def test_request_selects_everything_up_to_local_midnight_after_the_period() -> None:
    request = parse_analysis_request({**MARCH, "period": "week"}, ZONE, date(2026, 12, 5), None)
    assert request.until_filter.start_from is None
    # 9 March 00:00 in Amsterdam (CET, UTC+1) is 8 March 23:00 UTC.
    assert request.until_filter.start_before == datetime(2026, 3, 8, 23, tzinfo=UTC)


def test_source_counts_keep_a_fixed_order_and_skip_empty_sources() -> None:
    workouts = [
        workout(date(2026, 3, 2), intensity_source="met_table"),
        workout(date(2026, 3, 3), intensity_source="heart_rate"),
        workout(date(2026, 3, 4), intensity_source="met_table"),
    ]
    assert source_counts(workouts) == [("gemeten hartslag", 1), ("geschat uit de MET-tabel", 2)]


def test_volume_totals_per_week_and_longest_streak() -> None:
    days = [date(2026, 3, 2), date(2026, 3, 3), date(2026, 3, 5)]
    data = volume_tab.build(tab_inputs([workout(day) for day in days], {**MARCH, "period": "week"}))
    (row,) = data["rows"]
    assert (row["sessions"], row["duration_s"], row["distance_m"]) == (3, 10800.0, 15000.0)
    assert data["streak"].length_days == 2
    assert len(data["calendar"]) == volume_tab.CALENDAR_WEEKS


def test_intensity_keeps_measured_and_estimated_zones_apart() -> None:
    zones = [0, 600, 1200, 600, 600, 600]  # low 1800 s, threshold 600 s, high 1200 s
    workouts = [
        workout(date(2026, 3, 2), intensity_source="heart_rate", time_in_zones_s=zones),
        workout(date(2026, 3, 3), intensity_source="speed_model", time_in_zones_s=[3600] + [0] * 5),
    ]
    data = intensity_tab.build(tab_inputs(workouts, MARCH))
    assert data["measured"]["workout_count"] == 1
    assert data["measured"]["three_zones"].low == pytest.approx(0.5)
    assert data["estimated"]["chart"]["datasets"][0]["data"][0] == 1.0  # one hour below zone 1


def test_load_starts_at_the_first_workout_and_shows_todays_fitness() -> None:
    # One TRIMP of 42 on the only day: CTL = 42 / 42 = 1, ATL = 42 / 7 = 6.
    workouts = [workout(date(2026, 3, 2), trimp=42.0)]
    data = load_tab.build(tab_inputs(workouts, {"from": "2026-03-02", "to": "2026-03-02"}))
    assert data["today"].fitness == pytest.approx(1.0)
    assert data["today"].fatigue == pytest.approx(6.0)
    assert data["missing_trimp"] == 0


def test_guideline_counts_weeks_that_meet_both_parts() -> None:
    workouts = [
        workout(date(2026, 3, 2), moderate_min=100.0, vigorous_min=30.0),  # 100 + 2 x 30 = 160
        workout(date(2026, 3, 3), counts_as_strength=True, sport_code="pilates"),
        workout(date(2026, 3, 5), counts_as_strength=True, sport_code="pilates"),
    ]
    data = guideline_tab.build(tab_inputs(workouts, MARCH))
    assert data["summary"] == {"weeks": 1, "aerobic": 1, "strength": 1, "both": 1}


def test_records_link_to_the_workout_that_set_them() -> None:
    workouts = [workout(date(2026, 3, 2)), workout(date(2026, 3, 3), id=2, distance_m=8000.0)]
    (sport,) = records_tab.build(tab_inputs(workouts, MARCH))["sports"]
    longest = next(row for row in sport["rows"] if row["label"] == "Langste afstand")
    assert longest["workout_id"] == 2 and longest["value"] == "8,00 km"
