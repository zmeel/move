"""The tab builders of the analyses screen, on hand-made workouts (no database)."""

from dataclasses import replace
from datetime import UTC, date, datetime

import pytest

from move.analysis.workout_intensity import ZoneModel
from move.web.analyses import (
    condition_tab,
    guideline_tab,
    intensity_tab,
    load_tab,
    records_tab,
    volume_tab,
)
from move.web.analyses.condition_hrvt1 import hrvt1_chart, suunto_thresholds_chart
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
    zones = [0, 600, 1200, 600, 600, 600]
    seiler = [1800, 600, 1200]  # low, threshold, high
    workouts = [
        workout(
            date(2026, 3, 2),
            intensity_source="heart_rate",
            time_in_zones_s=zones,
            seiler_zones_s=seiler,
        ),
        workout(date(2026, 3, 3), intensity_source="speed_model", time_in_zones_s=[3600] + [0] * 5),
    ]
    data = intensity_tab.build(tab_inputs(workouts, MARCH))
    assert data["measured"]["workout_count"] == 1
    assert data["measured"]["three_zones"].low == pytest.approx(0.5)
    assert data["estimated"]["chart"]["datasets"][0]["data"][0] == 1.0  # one hour below zone 1
    assert data["estimated"]["three_zones"] is None  # no Seiler times stored
    assert data["karvonen_fallbacks"] == 0


def test_intensity_counts_workouts_zoned_on_hr_max_although_karvonen_was_chosen() -> None:
    measured = {"intensity_source": "heart_rate", "time_in_zones_s": [3600] + [0] * 5}
    workouts = [
        workout(date(2026, 3, 2), zone_method="hr_max", **measured),
        workout(date(2026, 3, 3), zone_method="karvonen", **measured),
    ]
    inputs = replace(tab_inputs(workouts, MARCH), zone_models=[ZoneModel(method="karvonen")])
    assert intensity_tab.build(inputs)["karvonen_fallbacks"] == 1


def test_load_starts_at_the_first_workout_and_shows_todays_fitness() -> None:
    # One TRIMP of 42 on the only day: CTL = 42 / 42 = 1, ATL = 42 / 7 = 6, TSB = 0.
    workouts = [workout(date(2026, 3, 2), trimp=42.0)]
    data = load_tab.build(tab_inputs(workouts, {"from": "2026-03-02", "to": "2026-03-02"}))
    trimp, pte = data["loads"]
    assert [text for _, text in trimp["today"]] == ["1", "6", "0"]
    assert trimp["missing"] == 0
    assert (pte["charts"], pte["missing"]) == ([], 1)


def test_load_with_pte_uses_the_same_formula_with_one_decimal() -> None:
    # PTE 3.5 on the only day: CTL = 3.5 / 42 = 0.083, ATL = 3.5 / 7 = 0.5.
    workouts = [workout(date(2026, 3, 2), suunto_pte=3.5)]
    data = load_tab.build(tab_inputs(workouts, {"from": "2026-03-02", "to": "2026-03-02"}))
    pte = data["loads"][1]
    assert [text for _, text in pte["today"]] == ["0,1", "0,5", "0,0"]
    assert pte["charts"][0]["title"] == "Fitheid, vermoeidheid en vorm (PTE)"


def test_trimp_is_compared_with_suunto_tss_and_pte() -> None:
    workouts = [
        workout(date(2026, 3, 2), trimp=40.0, suunto_tss=30.0, suunto_pte=2.0),
        workout(date(2026, 3, 3), trimp=80.0, suunto_tss=70.0, suunto_pte=3.0),
        workout(date(2026, 3, 4), trimp=120.0, suunto_tss=110.0, suunto_pte=4.0),
        workout(date(2026, 3, 5), trimp=60.0, suunto_tss=None, suunto_pte=None),
    ]
    tss, pte = load_tab.build(tab_inputs(workouts, MARCH))["comparisons"]
    assert [point["x"] for point in tss["scatter"]["datasets"][0]["data"]] == [30.0, 70.0, 110.0]
    assert pte["scatter"]["datasets"][0]["data"][0] == {"x": 2.0, "y": 40.0}
    assert pte["scatter"]["x_title"] == "Suunto PTE" and pte["rows"][0]["count"] == 3
    assert pte["rows"][0]["r"] == pytest.approx(1.0)  # TRIMP = 40 x (PTE - 1): one straight line


def test_guideline_counts_weeks_that_meet_both_parts() -> None:
    workouts = [
        workout(date(2026, 3, 2), moderate_min=100.0, vigorous_min=30.0),  # 100 + 2 x 30 = 160
        workout(date(2026, 3, 3), counts_as_strength=True, sport_code="pilates"),
        workout(date(2026, 3, 5), counts_as_strength=True, sport_code="pilates"),
    ]
    data = guideline_tab.build(tab_inputs(workouts, MARCH))
    assert data["summary"] == {"unfinished": 0, "weeks": 1, "aerobic": 1, "strength": 1, "both": 1}


def test_guideline_counts_the_whole_first_week_and_not_the_current_one() -> None:
    workouts = [workout(date(2026, 3, 2), moderate_min=150.0)]  # Monday
    data = guideline_tab.build(tab_inputs(workouts, {"from": "2026-03-04", "to": "2026-03-11"}))
    # Week of 2 March counts with its Monday; the week of 9 March is not over on 11 March.
    assert data["summary"] == {"unfinished": 1, "weeks": 1, "aerobic": 1, "strength": 0, "both": 0}


def test_records_link_to_the_workout_that_set_them() -> None:
    workouts = [workout(date(2026, 3, 2)), workout(date(2026, 3, 3), id=2, distance_m=8000.0)]
    (sport,) = records_tab.build(tab_inputs(workouts, MARCH))["sports"]
    longest = next(row for row in sport["rows"] if row["label"] == "Langste afstand")
    assert longest["workout_id"] == 2 and longest["value"] == "8,00 km"


def test_condition_averages_a_month_by_duration() -> None:
    rides = [
        workout(date(2026, 5, 2), sport_code="cycling", avg_speed_ms=5.0, duration_s=3 * 3600),
        workout(date(2026, 5, 9), sport_code="cycling", avg_speed_ms=8.0, duration_s=3600),
    ]
    speed_chart = condition_tab.cycling_charts(rides)[0]
    # (5 x 3 + 8 x 1) / 4 h = 5.75 m/s = 20.7 km/h; unweighted it would be 23.4 km/h
    assert speed_chart["datasets"][0]["data"] == [20.7]


def test_hrvt1_is_a_series_per_sport_with_links() -> None:
    walk = workout(date(2026, 3, 2), id=7, hrvt1_bpm=141.6)
    ride = workout(
        date(2026, 3, 3), id=8, sport_code="cycling", sport_name="Fietsen", hrvt1_bpm=132.0
    )
    spec = hrvt1_chart([walk, ride, workout(date(2026, 3, 4))])
    by_label = {series["label"]: series for series in spec["datasets"]}
    assert [point["y"] for point in by_label["Fietsen"]["data"]] == [132]
    assert by_label[walk.sport_name]["links"] == ["/workouts/7"]
    assert hrvt1_chart([workout(date(2026, 3, 4))]) is None


def test_suunto_thresholds_are_filled_aerobic_and_open_anaerobic_points() -> None:
    ride = workout(
        date(2026, 3, 3),
        id=8,
        sport_code="cycling",
        sport_name="Fietsen",
        suunto_aerobic_threshold_bpm=138.5,
        suunto_anaerobic_threshold_bpm=162.0,
    )
    spec = suunto_thresholds_chart([ride, workout(date(2026, 3, 4))])
    by_label = {series["label"]: series for series in spec["datasets"]}
    assert [point["y"] for point in by_label["Fietsen: aeroob"]["data"]] == [138]
    assert by_label["Fietsen: anaeroob"]["hollow"] is True
    assert suunto_thresholds_chart([workout(date(2026, 3, 4))]) is None
