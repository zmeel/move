"""The session charts of the spinning page: points over time, the chosen session highlighted."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from move.analysis.joint_sessions import TimedWorkout
from move.web.spinning_measures import (
    HIGHLIGHT_COLOR,
    HIGHLIGHT_RADIUS,
    POINT_RADIUS,
    PTE,
    TRIMP,
    SessionChartInput,
    SessionMeasure,
    outlier_count,
    session_chart,
)

AMSTERDAM = ZoneInfo("Europe/Amsterdam")
OLD_START = datetime(2026, 11, 3, 18, 0, tzinfo=UTC)
NEW_START = OLD_START + timedelta(days=7)
OLD = (TimedWorkout(1, None, OLD_START, 3000.0), TimedWorkout(2, 7, OLD_START, 3000.0))
NEW = (TimedWorkout(3, None, NEW_START, 3000.0), TimedWorkout(4, 7, NEW_START, 3000.0))
COLORS = {"Anna": "#2563eb", "Bert": "#ea580c"}


def chart_for(
    chosen_key: str, values: dict[int, float] | None = None, measure: SessionMeasure = TRIMP
) -> dict:
    """Two sessions, newest first as on the page; Bert (workout 4) has no value the last time."""
    data = SessionChartInput(
        pairs=[NEW, OLD], names={None: "Bert", 7: "Anna"}, colors=COLORS, chosen_key=chosen_key
    )
    return session_chart(data, values or {1: 80.04, 2: 95.0, 3: 70.0}, measure, AMSTERDAM)


def test_points_run_over_time_with_one_series_per_person() -> None:
    spec = chart_for("3-4")
    assert spec["kind"] == "scatter" and spec["x_dates"] and spec["time_zone"] == "Europe/Amsterdam"
    anna, bert = spec["datasets"]
    old_ms, new_ms = 1_793_728_800_000, 1_794_333_600_000  # 3 and 10 Nov 2026, 18:00 UTC
    assert anna["label"] == "Anna"
    assert anna["data"] == [{"x": old_ms, "y": 95.0}, {"x": new_ms, "y": None}]
    assert bert["data"] == [{"x": old_ms, "y": 80.0}, {"x": new_ms, "y": 70.0}]
    assert spec["links"] == ["/spinning?session=1-2", "/spinning?session=3-4"]


def test_the_chosen_session_gets_the_highlight_colour_and_size() -> None:
    anna, bert = chart_for("1-2")["datasets"]
    assert anna["point_colors"] == [HIGHLIGHT_COLOR, "#2563eb"]
    assert bert["point_colors"] == [HIGHLIGHT_COLOR, "#ea580c"]
    assert anna["point_sizes"] == [HIGHLIGHT_RADIUS, POINT_RADIUS]
    assert anna["color"] == "#2563eb"  # the legend keeps the person colour
    assert anna["hollow"]  # open circles: a point behind another stays visible


def test_a_trimp_above_200_is_left_out_as_an_outlier() -> None:
    trimps = {1: 80.0, 2: 200.0, 3: 200.1, 4: 450.0}
    anna, bert = chart_for("3-4", trimps)["datasets"]
    assert [point["y"] for point in anna["data"]] == [200.0, None]  # 200 itself stays
    assert [point["y"] for point in bert["data"]] == [80.0, None]
    assert outlier_count(trimps, TRIMP) == 2


def test_the_pte_chart_shows_the_scale_of_1_to_5() -> None:
    spec = chart_for("3-4", {1: 2.46, 2: 3.1, 3: 5.0, 4: 1.0}, PTE)
    anna, bert = spec["datasets"]
    assert spec["title"] == "PTE per gezamenlijke sessie" and spec["y_title"] == "PTE"
    assert [point["y"] for point in bert["data"]] == [2.5, 5.0]
    assert [point["y"] for point in anna["data"]] == [3.1, 1.0]
    assert outlier_count({1: 5.0}, PTE) == 0
