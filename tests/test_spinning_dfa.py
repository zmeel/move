"""The DFA charts of the spinning page: alpha1 per 30-s slot with gaps, and the level lines."""

from move.analysis.dfa_summary import DEFAULT_LEVELS, Alpha1Levels
from move.web.analyses.charts import REFERENCE_COLOR
from move.web.spinning_dfa import RiderDfa, alpha1_chart, ddfa_chart, level_lines

LABELS = ["19:00", "19:00", "19:01", "19:01", "19:02"]


def rider(name: str, levels: Alpha1Levels = DEFAULT_LEVELS) -> RiderDfa:
    """Windows in the middle of slots 1, 2 (no alpha1) and 4; ddfa twice in slot 0."""
    return RiderDfa(
        name=name,
        color="#123456",
        alpha1_offsets_s=[45.0, 75.0, 135.0],
        alpha1=[1.0, None, 0.6],
        ddfa_offsets_s=[0.0, 20.0],
        ddfa=[0.4, 0.2],
        levels=levels,
    )


def test_each_window_lands_in_its_slot_and_a_window_without_alpha1_is_a_gap() -> None:
    spec = alpha1_chart([rider("Anna")], LABELS)
    (series, *lines) = spec["datasets"]
    assert series["data"] == [None, 1.0, None, None, 0.6]  # 45 // 30 = 1, 135 // 30 = 4
    assert series["gaps"] is True and series["point_sizes"] == 2
    assert [line["label"] for line in lines] == ["Aerobe drempel (0,75)", "Anaerobe drempel (0,5)"]
    assert lines[0]["data"] == [0.75] * 5 and lines[0]["color"] == REFERENCE_COLOR


def test_riders_with_their_own_levels_get_their_own_lines() -> None:
    lines = level_lines([rider("Anna"), rider("Bert", Alpha1Levels(0.9, 0.6))], 2)
    labels = [line["label"] for line in lines]
    assert labels[2:] == ["Aerobe drempel Bert (0,9)", "Anaerobe drempel Bert (0,6)"]
    assert labels[0] == "Aerobe drempel Anna (0,75)" and lines[2]["color"] == "#123456"


def test_ddfa_is_averaged_per_thirty_seconds() -> None:
    (series,) = ddfa_chart([rider("Anna")], LABELS)["datasets"]
    assert series["data"][:2] == [0.3, None]  # (0.4 + 0.2) / 2
