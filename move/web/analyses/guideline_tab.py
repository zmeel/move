"""Tab Guideline (SPEC 8.4): per week 150 moderate-equivalent minutes and 2 strength days.

Weeks run Monday to Sunday. A period that starts mid-week still counts the whole first week; a
week that is not over at the end of the period is shown, but not counted as missed.
"""

from datetime import date, timedelta

from move.analysis import guideline
from move.db.queries.analysis_data import AnalysisWorkout
from move.web.analyses.charts import chart, dataset, day_label, reference_line
from move.web.analyses.inputs import TabInputs

MODERATE_COLOR = "#66bb6a"
VIGOROUS_COLOR = "#2e7d32"
STRENGTH_COLOR = "#6a1b9a"
LAST_DAY_OF_WEEK = timedelta(days=6)


def guideline_day(workout: AnalysisWorkout) -> guideline.GuidelineDay:
    """What a workout adds; strength counts by sport, also before its metrics are calculated."""
    return guideline.GuidelineDay(
        workout.day,
        workout.moderate_min or 0.0,
        workout.vigorous_min or 0.0,
        workout.counts_as_strength,
    )


def minutes_chart(weeks: list[guideline.GuidelineWeek]) -> dict:
    """Stacked bars: moderate minutes and vigorous minutes counted double, with the 150 line."""
    datasets = [
        dataset("Matig", [round(w.moderate_min) for w in weeks], MODERATE_COLOR),
        dataset("Zwaar × 2", [round(2 * w.vigorous_min) for w in weeks], VIGOROUS_COLOR),
        reference_line("Richtlijn: 150", guideline.WEEKLY_MODERATE_TARGET_MIN, len(weeks)),
    ]
    labels = [day_label(w.week_start) for w in weeks]
    title = "Minuten matig-intensief per week (zwaar telt dubbel)"
    return chart("bar", title, labels, datasets, y_title="minuten", stacked=True)


def strength_chart(weeks: list[guideline.GuidelineWeek]) -> dict:
    """Bars: days with muscle-strengthening activity per week, with the line at 2."""
    datasets = [
        dataset("Dagen", [w.strength_days for w in weeks], STRENGTH_COLOR),
        reference_line("Richtlijn: 2", guideline.WEEKLY_STRENGTH_DAYS_TARGET, len(weeks)),
    ]
    labels = [day_label(w.week_start) for w in weeks]
    return chart("bar", "Dagen met spierversterkende activiteit", labels, datasets, y_title="dagen")


def summary(weeks: list[guideline.GuidelineWeek], last_day: date) -> dict:
    """How many finished weeks met each part of the guideline, and both."""
    finished = [w for w in weeks if w.week_start + LAST_DAY_OF_WEEK <= last_day]
    return {
        "unfinished": len(weeks) - len(finished),
        **counted_weeks(finished),
    }


def counted_weeks(weeks: list[guideline.GuidelineWeek]) -> dict:
    """The number of weeks, and of weeks that met each part of the guideline and both."""
    return {
        "weeks": len(weeks),
        "aerobic": sum(w.aerobic_met for w in weeks),
        "strength": sum(w.strength_met for w in weeks),
        "both": sum(w.aerobic_met and w.strength_met for w in weeks),
    }


def build(inputs: TabInputs) -> dict:
    """The guideline per week in the period."""
    request = inputs.request
    first_monday = guideline.week_start(request.first_day)
    days = [guideline_day(w) for w in inputs.workouts if w.day >= first_monday]
    weeks = guideline.guideline_weeks(days, request.first_day, request.last_day)
    return {
        "charts": [minutes_chart(weeks), strength_chart(weeks)],
        "summary": summary(weeks, request.last_day),
        "strength_sports": sorted({w.sport_name for w in inputs.in_period if w.counts_as_strength}),
    }
