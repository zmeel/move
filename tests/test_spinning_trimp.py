"""The TRIMP chart of the spinning page: points over time, the chosen session highlighted."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from move.analysis.joint_sessions import TimedWorkout
from move.web.spinning_trimp import (
    HIGHLIGHT_COLOR,
    HIGHLIGHT_RADIUS,
    POINT_RADIUS,
    TrimpChartInput,
    outlier_count,
    trimp_chart,
)

AMSTERDAM = ZoneInfo("Europe/Amsterdam")
OLD_START = datetime(2026, 11, 3, 18, 0, tzinfo=UTC)
NEW_START = OLD_START + timedelta(days=7)
OLD = (TimedWorkout(1, None, OLD_START, 3000.0), TimedWorkout(2, 7, OLD_START, 3000.0))
NEW = (TimedWorkout(3, None, NEW_START, 3000.0), TimedWorkout(4, 7, NEW_START, 3000.0))
COLORS = {"Anna": "#2563eb", "Bert": "#ea580c"}


def chart_for(chosen_key: str, trimps: dict[int, float] | None = None) -> dict:
    """Two sessions, newest first as on the page; Bert (workout 4) has no TRIMP the last time."""
    data = TrimpChartInput(
        pairs=[NEW, OLD],
        names={None: "Bert", 7: "Anna"},
        colors=COLORS,
        trimps=trimps or {1: 80.04, 2: 95.0, 3: 70.0},
        chosen_key=chosen_key,
    )
    return trimp_chart(data, AMSTERDAM)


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
    assert outlier_count(trimps) == 2
