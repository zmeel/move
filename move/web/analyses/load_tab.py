"""Tab Load (SPEC 8.3): fitness, fatigue and form, ACWR, and our TRIMP against Suunto TSS.

The exponential averages need history, so they start at the first workout, also before the
period; only the period is shown.
"""

from collections import defaultdict

from move.analysis import training_load
from move.analysis.statistics import pearson_correlation
from move.db.queries.analysis_data import AnalysisWorkout
from move.web.analyses.charts import chart, dataset, day_label, reference_line
from move.web.analyses.inputs import TabInputs
from move.web.sport_colors import DEFAULT_SPORT_COLOR, SPORT_COLORS

FITNESS_COLOR = "#1565c0"
FATIGUE_COLOR = "#c62828"
FORM_COLOR = "#f9a825"
ACWR_COLOR = "#0b6e4f"


def daily_series(inputs: TabInputs) -> list[training_load.LoadDay]:
    """CTL, ATL and TSB per day from the first workout; TRIMP is the daily load."""
    loads = [(w.day, w.trimp) for w in inputs.workouts if w.trimp is not None]
    if not loads:
        return []
    first = min(inputs.workouts[0].day, inputs.request.first_day)
    daily = training_load.daily_loads(loads, first, inputs.request.last_day)
    return training_load.fitness_fatigue_form(daily, first)


def fitness_chart(days: list[training_load.LoadDay]) -> dict:
    """Lines: fitness (CTL), fatigue (ATL) and form (TSB)."""
    datasets = [
        dataset("Fitheid (CTL, 42 d)", [round(d.fitness, 1) for d in days], FITNESS_COLOR),
        dataset("Vermoeidheid (ATL, 7 d)", [round(d.fatigue, 1) for d in days], FATIGUE_COLOR),
        dataset("Vorm (TSB)", [round(d.form, 1) for d in days], FORM_COLOR),
    ]
    labels = [day_label(d.day) for d in days]
    return chart("line", "Fitheid, vermoeidheid en vorm", labels, datasets, y_title="TRIMP")


def acwr_chart(days: list[training_load.LoadDay], ratios: list[float | None]) -> dict:
    """ACWR per day with the 0.8 and 1.5 limits."""
    values = [None if ratio is None else round(ratio, 2) for ratio in ratios]
    datasets = [
        dataset("ACWR", values, ACWR_COLOR),
        reference_line("1,5: hoog", training_load.ACWR_HIGH, len(days)),
        reference_line("0,8: laag", training_load.ACWR_LOW, len(days)),
    ]
    labels = [day_label(d.day) for d in days]
    return chart("line", "Acute : chronische belasting (ACWR)", labels, datasets)


def flagged_days(ratios: list[float | None]) -> dict:
    """Number of days above 1.5 and below 0.8."""
    known = [ratio for ratio in ratios if ratio is not None]
    high = sum(ratio > training_load.ACWR_HIGH for ratio in known)
    return {"high": high, "low": sum(ratio < training_load.ACWR_LOW for ratio in known)}


def tss_pairs(workouts: list[AnalysisWorkout]) -> dict[str, list[tuple[float, float]]]:
    """(Suunto TSS, TRIMP) per sport name, for workouts that have both."""
    pairs: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for workout in workouts:
        if workout.trimp is not None and workout.suunto_tss:
            pairs[workout.sport_name].append((workout.suunto_tss, workout.trimp))
    return pairs


def validation(workouts: list[AnalysisWorkout], colors: dict[str, str]) -> tuple[dict, list[dict]]:
    """Scatter of TRIMP against Suunto TSS per sport, with the correlation per sport."""
    datasets, rows = [], []
    for sport_name, points in tss_pairs(workouts).items():
        data = [{"x": round(tss, 1), "y": round(trimp, 1)} for tss, trimp in points]
        datasets.append(dataset(sport_name, data, colors.get(sport_name, DEFAULT_SPORT_COLOR)))
        correlation = pearson_correlation([p[0] for p in points], [p[1] for p in points])
        rows.append({"sport": sport_name, "count": len(points), "r": correlation})
    title = "Onze TRIMP tegenover Suunto TSS"
    scatter = chart("scatter", title, None, datasets, x_title="Suunto TSS", y_title="TRIMP")
    return scatter, rows


def build(inputs: TabInputs) -> dict:
    """Load over time and the comparison with Suunto TSS."""
    all_days = daily_series(inputs)
    ratios = training_load.acute_chronic_ratio([d.load for d in all_days])
    start = next((i for i, d in enumerate(all_days) if d.day >= inputs.request.first_day), 0)
    days, ratios = all_days[start:], ratios[start:]
    colors = {
        w.sport_name: SPORT_COLORS.get(w.sport_code, DEFAULT_SPORT_COLOR) for w in inputs.in_period
    }
    scatter, correlations = validation(inputs.in_period, colors)
    return {
        "charts": [fitness_chart(days), acwr_chart(days, ratios)] if days else [],
        "today": days[-1] if days else None,
        "flags": flagged_days(ratios),
        "scatter": scatter,
        "correlations": correlations,
        "missing_trimp": sum(w.trimp is None for w in inputs.in_period),
    }
