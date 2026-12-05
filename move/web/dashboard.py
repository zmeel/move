"""The dashboard: this week against last week, today's load, the guideline and the latest workouts.

Built from the same AnalysisWorkout list as the analyses screen, so the numbers agree.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from move.analysis import guideline, training_load
from move.analysis.volume import week_start
from move.db.queries.analysis_data import AnalysisWorkout
from move.web.analyses.guideline_tab import guideline_day
from move.web.analyses.inputs import TabInputs
from move.web.analyses.load_tab import daily_series

LATEST_WORKOUT_COUNT = 5
DAYS_PER_WEEK = 7


@dataclass(frozen=True)
class WeekTotals:
    """What one week added up to; moderate-equivalent minutes count vigorous minutes double."""

    sessions: int
    duration_s: float
    distance_m: float
    moderate_equivalent_min: float
    trimp: float


def week_totals(workouts: list[AnalysisWorkout], first: date, last: date) -> WeekTotals:
    """Totals of the workouts from `first` up to and including `last`."""
    week = [w for w in workouts if first <= w.day <= last]
    return WeekTotals(
        len(week),
        sum(w.duration_s for w in week),
        sum(w.distance_m or 0.0 for w in week),
        sum(
            (w.moderate_min or 0.0) + guideline.VIGOROUS_WEIGHT * (w.vigorous_min or 0.0)
            for w in week
        ),
        sum(w.trimp or 0.0 for w in week),
    )


def week_comparison(workouts: list[AnalysisWorkout], today: date) -> dict[str, WeekTotals]:
    """This week (Monday up to today) and the whole of last week."""
    monday = week_start(today)
    last_monday = monday - timedelta(days=DAYS_PER_WEEK)
    return {
        "this_week": week_totals(workouts, monday, today),
        "last_week": week_totals(workouts, last_monday, monday - timedelta(days=1)),
    }


def load_today(inputs: TabInputs) -> dict | None:
    """Fitness, fatigue, form and ACWR of the last day, or None without any TRIMP."""
    days = daily_series(inputs)
    if not days:
        return None
    ratios = training_load.acute_chronic_ratio([day.load for day in days])
    return {"day": days[-1], "acwr": ratios[-1]}


def guideline_this_week(workouts: list[AnalysisWorkout], today: date) -> guideline.GuidelineWeek:
    """The guideline check of the current week so far."""
    monday = week_start(today)
    days = [guideline_day(w) for w in workouts if monday <= w.day <= today]
    return guideline.guideline_weeks(days, monday, today)[0]


def build_dashboard(inputs: TabInputs) -> dict:
    """Everything the dashboard shows except the sync status; today is the last day of inputs."""
    today = inputs.request.last_day
    return {
        "weeks": week_comparison(inputs.workouts, today),
        "load": load_today(inputs),
        "guideline": guideline_this_week(inputs.workouts, today),
        "latest": list(reversed(inputs.workouts[-LATEST_WORKOUT_COUNT:])),
        "targets": {
            "minutes": guideline.WEEKLY_MODERATE_TARGET_MIN,
            "strength_days": guideline.WEEKLY_STRENGTH_DAYS_TARGET,
        },
    }
