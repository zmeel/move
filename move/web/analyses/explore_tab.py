"""Tab Verkennen: a free choice of variables, people (together or apart) and sport.

Chart 1 shows a variable over time: a point per workout, or one value per week, month or year
(summed, averaged or the highest value, per variable). Chart 2 shows one variable against
another, a point per workout, with Pearson's r per series. Points are open circles, so a point
behind another stays visible; a click on a point opens the workout.
"""

from collections import defaultdict
from datetime import date, timedelta

from move.analysis.aggregation import MAXIMUM, MEAN, SUM, WeightedValue, aggregate
from move.analysis.statistics import pearson_correlation
from move.analysis.volume import MONTH, WEEK, YEAR, period_start
from move.db.queries.explore_data import ExploreWorkout
from move.web.analyses.charts import chart, dataset, period_label
from move.web.analyses.explore_groups import ExploreInputs, Group, chart_groups
from move.web.analyses.explore_request import PER_WORKOUT, ChartChoice
from move.web.analyses.explore_variables import Variable

MS_PER_S = 1000
DAYS_PER_WEEK = 7
GROUPING_NAMES = {PER_WORKOUT: "workout", WEEK: "week", MONTH: "maand", YEAR: "jaar"}
METHOD_NOTES = {
    SUM: "Per periode opgeteld.",
    MEAN: "Per periode het gemiddelde van de workouts.",
    MAXIMUM: "Per periode de hoogste waarde.",
}
WEIGHTED_NOTE = "Per periode het gemiddelde, gewogen naar de duur van de workouts."


def shown_value(workout: ExploreWorkout, variable: Variable) -> float | None:
    """The workout's value in the UI unit, or None when it lacks the value."""
    return variable.shown(workout.values[variable.key])


def rounded(value: float, variable: Variable) -> float:
    """One decimal more than the variable is shown with, so a chart stays smooth."""
    return round(value, variable.decimals + 1)


def workout_series(group: Group, variable: Variable) -> dict:
    """A point per workout of the group that has the value: x is the start in ms since 1970."""
    points, links = [], []
    for workout in group.workouts:
        value = shown_value(workout, variable)
        if value is not None:
            points.append(
                {
                    "x": round(workout.start_time.timestamp() * MS_PER_S),
                    "y": rounded(value, variable),
                }
            )
            links.append(f"/workouts/{workout.id}")
    return dataset(group.label, points, group.color, links=links, hollow=True)


def next_period(start: date, grouping: str) -> date:
    """The first day of the next week, month or year."""
    if grouping == WEEK:
        return start + timedelta(days=DAYS_PER_WEEK)
    if grouping == MONTH:
        return date(start.year + start.month // 12, start.month % 12 + 1, 1)
    return date(start.year + 1, 1, 1)


def period_starts(first_day: date, last_day: date, grouping: str) -> list[date]:
    """The first day of every week, month or year that overlaps the period."""
    starts, current = [], period_start(first_day, grouping)
    while current <= last_day:
        starts.append(current)
        current = next_period(current, grouping)
    return starts


def period_series(group: Group, variable: Variable, starts: list[date], grouping: str) -> dict:
    """One value per period: combined with the variable's method; a sum is 0 without workouts."""
    buckets: dict[date, list[WeightedValue]] = defaultdict(list)
    for workout in group.workouts:
        value = shown_value(workout, variable)
        if value is not None:
            weight_s = workout.values["duration_s"] or 0.0
            buckets[period_start(workout.day, grouping)].append(WeightedValue(value, weight_s))
    values = [aggregate(buckets[start], variable.method) for start in starts]
    if variable.method == SUM:
        values = [value or 0.0 for value in values]
    return dataset(
        group.label, [None if v is None else rounded(v, variable) for v in values], group.color
    )


def time_chart(inputs: ExploreInputs, choice: ChartChoice, groups: list[Group]) -> dict:
    """Chart 1: the variable over time, per workout (points) or per period (bars or a line)."""
    title = f"{choice.y.label} per {GROUPING_NAMES[choice.grouping]}"
    if choice.grouping == PER_WORKOUT:
        datasets = [workout_series(group, choice.y) for group in groups]
        spec = chart("scatter", title, None, datasets, y_title=choice.y.axis_title)
        return {**spec, "x_dates": True, "time_zone": inputs.zone.key}
    starts = period_starts(inputs.first_day, inputs.last_day, choice.grouping)
    datasets = [period_series(group, choice.y, starts, choice.grouping) for group in groups]
    labels = [period_label(start, choice.grouping) for start in starts]
    kind = "bar" if choice.y.method == SUM else "line"
    return chart(kind, title, labels, datasets, y_title=choice.y.axis_title)


def method_note(choice: ChartChoice) -> str:
    """How the values of a period are combined; nothing per workout."""
    if choice.grouping == PER_WORKOUT:
        return ""
    return METHOD_NOTES.get(choice.y.method, WEIGHTED_NOTE)


def scatter_series(group: Group, x: Variable, y: Variable) -> tuple[dict, dict]:
    """A point per workout with both values, and the group's correlation row."""
    points, links = [], []
    for workout in group.workouts:
        x_value, y_value = shown_value(workout, x), shown_value(workout, y)
        if x_value is not None and y_value is not None:
            points.append({"x": rounded(x_value, x), "y": rounded(y_value, y)})
            links.append(f"/workouts/{workout.id}")
    correlation = pearson_correlation([p["x"] for p in points], [p["y"] for p in points])
    row = {"label": group.label, "count": len(points), "r": correlation}
    return dataset(group.label, points, group.color, links=links, hollow=True), row


def scatter_chart(choice: ChartChoice, groups: list[Group]) -> tuple[dict, list[dict]]:
    """Chart 2: y against x, a point per workout, with the correlation per series."""
    pairs = [scatter_series(group, choice.x, choice.y) for group in groups]
    title = f"{choice.y.label} tegenover {choice.x.label}"
    spec = chart(
        "scatter",
        title,
        None,
        [series for series, _ in pairs],
        x_title=choice.x.axis_title,
        y_title=choice.y.axis_title,
    )
    return spec, [row for _, row in pairs]


def missing_count(groups: list[Group], variables: list[Variable]) -> int:
    """Workouts of the chart that lack one of its variables."""
    workouts = [workout for group in groups for workout in group.workouts]
    return sum(any(workout.values[v.key] is None for v in variables) for workout in workouts)


def build_explore(inputs: ExploreInputs, time: ChartChoice, scatter: ChartChoice) -> dict:
    """Both charts with their choices, notes and the workouts left out for a missing value."""
    time_groups, scatter_groups = chart_groups(inputs, time), chart_groups(inputs, scatter)
    scatter_spec, correlations = scatter_chart(scatter, scatter_groups)
    return {
        "workout_count": len(inputs.workouts),
        "time": {
            "choice": time,
            "chart": time_chart(inputs, time, time_groups),
            "note": method_note(time),
            "missing": missing_count(time_groups, [time.y]),
        },
        "scatter": {
            "choice": scatter,
            "chart": scatter_spec,
            "correlations": correlations,
            "missing": missing_count(scatter_groups, [scatter.x, scatter.y]),
        },
    }
