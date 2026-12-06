"""The scoreboard, bars and lead chart of the competition page, from hand-made lines."""

from datetime import date, timedelta

from move.analysis.competition import CompetitorLines
from move.web.competition_charts import area_points, lead_chart, lighten, race_rows, sport_shade
from move.web.competition_page import (
    Season,
    catch_up_text,
    gap_text,
    per_day_text,
    score_columns,
    score_rows,
)

TODAY = date(2026, 1, 5)  # a Monday
DAYS = [date(2026, 1, 1) + timedelta(days=offset) for offset in range(5)]
RUNNING = Season(2026, DAYS, TODAY)
LINES = {
    "Anna": CompetitorLines([1.0, 1.0, 1.0, 1.0, 3.0], {"walking": [1.0, 1.0, 1.0, 1.0, 3.0]}),
    "Bert": CompetitorLines([0.0, 2.0, 2.0, 2.0, 2.0], {"cycling": [0.0, 2.0, 2.0, 2.0, 2.0]}),
}
SCORES = [("Anna", 3.0), ("Bert", 2.0)]
COLORS = {"Anna": "#2563eb", "Bert": "#ea580c"}


def test_texts_for_the_gap_and_catching_up() -> None:
    assert per_day_text(0.5) == "30 min per dag" and per_day_text(1.25) == "1,2 u per dag"
    assert gap_text(1, 1.0, 2) == "1,0 u voor" and gap_text(2, 1.0, 2) == "1,0 u achter"
    assert gap_text(1, 0.0, 2) == "gelijk" and gap_text(1, 0.0, 1) == ""
    assert RUNNING.remaining_days == 360  # 5 January → 31 December
    assert catch_up_text(2, 3.6, RUNNING) == "1 min per dag extra nodig"  # 3.6 h / 360 days
    assert catch_up_text(1, 3.6, RUNNING) == ""


def test_the_running_year_has_week_month_and_projection_columns() -> None:
    titles = [title for title, _, _ in score_columns(RUNNING)]
    assert titles == [
        "Deze week",
        "Deze maand",
        "Gem. per week",
        "Dagen gesport",
        "Prognose 31 dec",
    ]
    final = Season(2025, DAYS, TODAY)
    assert [title for title, _, _ in score_columns(final)] == ["Gem. per week", "Dagen gesport"]


def test_rows_mark_the_highest_value_of_each_column() -> None:
    rows = score_rows(SCORES, LINES, COLORS, score_columns(RUNNING))
    anna, bert = ([cell.text for cell in row.cells] for row in rows)
    assert anna == ["2,0 u", "3,0 u", "4,2 u", "2", "219 u"]  # 3/5×7 = 4.2; 3/5×365 = 219
    assert bert == ["0,0 u", "2,0 u", "2,8 u", "1", "146 u"]
    assert [cell.best for cell in rows[0].cells] == [True, True, True, True, True]


def test_bars_are_relative_to_the_leader() -> None:
    sports = [("walking", "Wandelen"), ("cycling", "Fietsen")]
    first, second = race_rows(SCORES, LINES, COLORS, sports)
    assert first.width_pct == 100.0 and first.gap_text == "koploper"
    assert round(second.width_pct, 1) == 66.7 and second.gap_text == "1,0 u achter"
    assert [segment.width_pct for segment in second.segments] == [0.0, 100.0]


def test_sports_are_shades_of_the_persons_colour() -> None:
    assert lighten("#000000", 0.5) == "#808080"  # 0 + (255 − 0) × 0.5 = 127.5 → 128
    assert sport_shade("#2563eb", 0, 3) == "#2563eb"
    assert sport_shade("#000000", 2, 3) == lighten("#000000", 0.65)
    assert sport_shade("#2563eb", 0, 1) == "#2563eb"


def test_lead_areas_lie_above_and_below_the_zero_line() -> None:
    points = area_points([1.0, -1.0], lambda hours: max(hours, 0.0), 2, 1.0)
    assert points == "0.0,100.0 0.0,10.0 1000.0,100.0 1000.0,100.0"
    chart = lead_chart(LINES, COLORS, 2026)
    assert chart.days_ahead == (2, 3) and chart.leader == 0 and chart.lead_text == "1,0 u"
    assert lead_chart({"Anna": LINES["Anna"]}, COLORS, 2026) is None
