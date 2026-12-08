"""Tab Load (SPEC 8.3): fitness, fatigue and form, ACWR, and our TRIMP against Suunto's values.

The daily load is our TRIMP or Suunto's PTE, chosen on the page. The exponential averages need
history, so they start at the first workout, also before the period; only the period is shown.
"""

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass

from move.analysis import training_load
from move.analysis.statistics import pearson_correlation
from move.db.queries.analysis_data import AnalysisWorkout
from move.web.analyses.charts import chart, dataset, day_label, reference_line
from move.web.analyses.inputs import TabInputs
from move.web.formatting import dutch_decimal
from move.web.sport_colors import DEFAULT_SPORT_COLOR, SPORT_COLORS

FITNESS_COLOR = "#1565c0"
FATIGUE_COLOR = "#c62828"
FORM_COLOR = "#f9a825"
ACWR_COLOR = "#0b6e4f"

WorkoutValue = Callable[[AnalysisWorkout], float | None]


@dataclass(frozen=True)
class Measure:
    """A value per workout: its key on the page, its label and the decimals it is shown with."""

    key: str
    label: str
    value: WorkoutValue
    decimals: int


TRIMP = Measure("trimp", "TRIMP", lambda workout: workout.trimp, 0)
PTE = Measure("pte", "PTE", lambda workout: workout.suunto_pte, 1)
TSS = Measure("tss", "TSS", lambda workout: workout.suunto_tss, 0)
LOAD_MEASURES = (TRIMP, PTE)
SUUNTO_REFERENCES = (TSS, PTE)


def daily_series(inputs: TabInputs, measure: Measure = TRIMP) -> list[training_load.LoadDay]:
    """CTL, ATL and TSB per day from the first workout; the measure is the daily load."""
    loads = [(w.day, measure.value(w)) for w in inputs.workouts if measure.value(w) is not None]
    if not loads:
        return []
    first = min(inputs.workouts[0].day, inputs.request.first_day)
    daily = training_load.daily_loads(loads, first, inputs.request.last_day)
    return training_load.fitness_fatigue_form(daily, first)


def rounded(values: list[float], measure: Measure) -> list[float]:
    """Values rounded for a chart: one decimal more than the measure is shown with."""
    return [round(value, measure.decimals + 1) for value in values]


def fitness_chart(days: list[training_load.LoadDay], measure: Measure) -> dict:
    """Lines: fitness (CTL), fatigue (ATL) and form (TSB)."""
    datasets = [
        dataset("Fitheid (CTL, 42 d)", rounded([d.fitness for d in days], measure), FITNESS_COLOR),
        dataset(
            "Vermoeidheid (ATL, 7 d)", rounded([d.fatigue for d in days], measure), FATIGUE_COLOR
        ),
        dataset("Vorm (TSB)", rounded([d.form for d in days], measure), FORM_COLOR),
    ]
    labels = [day_label(d.day) for d in days]
    title = f"Fitheid, vermoeidheid en vorm ({measure.label})"
    return chart("line", title, labels, datasets, y_title=measure.label)


def acwr_chart(
    days: list[training_load.LoadDay], ratios: list[float | None], measure: Measure
) -> dict:
    """ACWR per day with the 0.8 and 1.5 limits."""
    values = [None if ratio is None else round(ratio, 2) for ratio in ratios]
    datasets = [
        dataset("ACWR", values, ACWR_COLOR),
        reference_line("1,5: hoog", training_load.ACWR_HIGH, len(days)),
        reference_line("0,8: laag", training_load.ACWR_LOW, len(days)),
    ]
    labels = [day_label(d.day) for d in days]
    title = f"Acute : chronische belasting (ACWR, {measure.label})"
    return chart("line", title, labels, datasets)


def flagged_days(ratios: list[float | None]) -> dict:
    """Number of days above 1.5 and below 0.8."""
    known = [ratio for ratio in ratios if ratio is not None]
    high = sum(ratio > training_load.ACWR_HIGH for ratio in known)
    return {"high": high, "low": sum(ratio < training_load.ACWR_LOW for ratio in known)}


def today_figures(day: training_load.LoadDay, measure: Measure) -> list[tuple[str, str]]:
    """Fitness, fatigue and form of the last day, as Dutch text."""
    return [
        ("Fitheid (CTL)", dutch_decimal(day.fitness, measure.decimals)),
        ("Vermoeidheid (ATL)", dutch_decimal(day.fatigue, measure.decimals)),
        ("Vorm (TSB)", dutch_decimal(day.form, measure.decimals)),
    ]


def load_view(inputs: TabInputs, measure: Measure) -> dict:
    """Charts and figures of the load over time with this measure as the daily load."""
    all_days = daily_series(inputs, measure)
    ratios = training_load.acute_chronic_ratio([d.load for d in all_days])
    start = next((i for i, d in enumerate(all_days) if d.day >= inputs.request.first_day), 0)
    days, ratios = all_days[start:], ratios[start:]
    return {
        "key": measure.key,
        "label": measure.label,
        "charts": [fitness_chart(days, measure), acwr_chart(days, ratios, measure)] if days else [],
        "today": today_figures(days[-1], measure) if days else [],
        "flags": flagged_days(ratios),
        "missing": sum(measure.value(w) is None for w in inputs.in_period),
    }


def reference_pairs(workouts: list[AnalysisWorkout], reference: Measure) -> dict[str, list]:
    """(Suunto value, TRIMP) per sport name, for workouts that have both."""
    pairs: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for workout in workouts:
        if workout.trimp is not None and reference.value(workout):
            pairs[workout.sport_name].append((reference.value(workout), workout.trimp))
    return pairs


def comparison_view(workouts: list[AnalysisWorkout], colors: dict, reference: Measure) -> dict:
    """Scatter of TRIMP against a Suunto value per sport, with the correlation per sport."""
    datasets, rows = [], []
    for sport_name, points in reference_pairs(workouts, reference).items():
        data = [{"x": round(x, 1), "y": round(trimp, 1)} for x, trimp in points]
        datasets.append(dataset(sport_name, data, colors.get(sport_name, DEFAULT_SPORT_COLOR)))
        correlation = pearson_correlation([p[0] for p in points], [p[1] for p in points])
        rows.append({"sport": sport_name, "count": len(points), "r": correlation})
    x_title = f"Suunto {reference.label}"
    title = f"Onze TRIMP tegenover {x_title}"
    scatter = chart("scatter", title, None, datasets, x_title=x_title, y_title="TRIMP")
    return {"key": reference.key, "label": reference.label, "scatter": scatter, "rows": rows}


def build(inputs: TabInputs) -> dict:
    """Load over time per measure (TRIMP, PTE) and our TRIMP against Suunto TSS and PTE."""
    colors = {
        w.sport_name: SPORT_COLORS.get(w.sport_code, DEFAULT_SPORT_COLOR) for w in inputs.in_period
    }
    return {
        "loads": [load_view(inputs, measure) for measure in LOAD_MEASURES],
        "comparisons": [
            comparison_view(inputs.in_period, colors, reference) for reference in SUUNTO_REFERENCES
        ],
    }
