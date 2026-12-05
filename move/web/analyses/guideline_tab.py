"""Tab Guideline (SPEC 8.4): per week 150 moderate-equivalent minutes and 2 strength days."""

from move.analysis import guideline
from move.db.queries.analysis_data import AnalysisWorkout
from move.web.analyses.charts import chart, dataset, day_label, reference_line
from move.web.analyses.inputs import TabInputs

MODERATE_COLOR = "#66bb6a"
VIGOROUS_COLOR = "#2e7d32"
STRENGTH_COLOR = "#6a1b9a"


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


def summary(weeks: list[guideline.GuidelineWeek]) -> dict:
    """How many weeks met each part of the guideline, and both."""
    return {
        "weeks": len(weeks),
        "aerobic": sum(w.aerobic_met for w in weeks),
        "strength": sum(w.strength_met for w in weeks),
        "both": sum(w.aerobic_met and w.strength_met for w in weeks),
    }


def build(inputs: TabInputs) -> dict:
    """The guideline per week in the period."""
    days = [guideline_day(workout) for workout in inputs.in_period]
    request = inputs.request
    weeks = guideline.guideline_weeks(days, request.first_day, request.last_day)
    return {
        "charts": [minutes_chart(weeks), strength_chart(weeks)],
        "summary": summary(weeks),
        "strength_sports": sorted({w.sport_name for w in inputs.in_period if w.counts_as_strength}),
    }
