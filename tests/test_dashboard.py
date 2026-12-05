"""The dashboard numbers, on hand-made workouts (Saturday 5 December 2026 is 'today')."""

from datetime import date

import pytest

from move.web.dashboard import build_dashboard, week_comparison
from tests.analysis_helpers import tab_inputs, workout

TODAY = {"from": "2026-12-05", "to": "2026-12-05"}


def test_this_week_runs_from_monday_and_last_week_is_whole() -> None:
    workouts = [
        workout(date(2026, 11, 23), moderate_min=30.0),  # Monday of last week
        workout(date(2026, 11, 29), moderate_min=20.0, vigorous_min=10.0),  # Sunday of last week
        workout(date(2026, 11, 30), trimp=50.0),  # Monday of this week
    ]
    weeks = week_comparison(workouts, date(2026, 12, 5))
    assert weeks["last_week"].sessions == 2
    assert weeks["last_week"].moderate_equivalent_min == pytest.approx(30 + 20 + 2 * 10)
    assert (weeks["this_week"].sessions, weeks["this_week"].trimp) == (1, 50.0)


def test_dashboard_has_guideline_load_and_latest_newest_first() -> None:
    workouts = [
        workout(date(2026, 12, 1), id=1, moderate_min=160.0, trimp=42.0),
        workout(date(2026, 12, 2), id=2, counts_as_strength=True),
    ]
    dashboard = build_dashboard(tab_inputs(workouts, TODAY))
    assert dashboard["guideline"].aerobic_met and dashboard["guideline"].strength_days == 1
    assert [w.id for w in dashboard["latest"]] == [2, 1]
    assert dashboard["load"]["day"].day == date(2026, 12, 5)


def test_dashboard_without_trimp_has_no_load() -> None:
    assert build_dashboard(tab_inputs([workout(date(2026, 12, 1))], TODAY))["load"] is None
