"""Tab Intensity (SPEC 8.2): time per zone, measured and estimated apart, and the 3-zone model."""

from collections import defaultdict
from datetime import date

from move.analysis import three_zone
from move.analysis.workout_intensity import ZONES_ON_HR_MAX, ZONES_ON_KARVONEN, ZoneModel
from move.db.queries.analysis_data import AnalysisWorkout
from move.web.analyses.charts import ZONE_COLORS, chart, dataset, month_label
from move.web.analyses.inputs import TabInputs

ZONE_LABELS = ("Onder zone 1", "Zone 1", "Zone 2", "Zone 3", "Zone 4", "Zone 5")
ZONE_COUNT = 6
SEILER_ZONE_COUNT = 3
SECONDS_PER_HOUR = 3600
DISTRIBUTION_LABELS = {
    three_zone.POLARIZED: "gepolariseerd: veel laag, weinig drempel, wat hoog",
    three_zone.PYRAMIDAL: "piramidaal: vooral laag, minder drempel, het minst hoog",
    three_zone.MIXED: "gemengd: vooral laag, meer hoog dan drempel, maar niet gepolariseerd",
    three_zone.THRESHOLD: "drempelgericht: de meeste tijd rond de drempel",
    three_zone.HIGH_INTENSITY: "vooral hoge intensiteit",
    three_zone.NO_DATA: "geen gegevens",
}
METHOD_LABELS = {"hr_max": "% van HRmax", "karvonen": "% van de hartslagreserve (Karvonen)"}


def with_zones(workouts: list[AnalysisWorkout], source: str) -> list[AnalysisWorkout]:
    """Workouts of one intensity source that have time per zone."""
    return [w for w in workouts if w.intensity_source == source and w.time_in_zones_s]


def summed_zones(
    workouts: list[AnalysisWorkout], column: str = "time_in_zones_s", count: int = ZONE_COUNT
) -> list[float]:
    """Seconds per zone over all workouts that have them."""
    totals = [0.0] * count
    for workout in workouts:
        for index, seconds in enumerate(getattr(workout, column) or []):
            totals[index] += seconds
    return totals


def zone_block(workouts: list[AnalysisWorkout], title: str) -> dict:
    """Hours per zone, the three-zone shares and what kind of distribution it is."""
    totals = summed_zones(workouts)
    hours = [round(seconds / SECONDS_PER_HOUR, 2) for seconds in totals]
    bars = dataset("uur", hours, list(ZONE_COLORS))
    shares = three_zone.three_zones(summed_zones(workouts, "seiler_zones_s", SEILER_ZONE_COUNT))
    return {
        "workout_count": len(workouts),
        "chart": chart("bar", title, list(ZONE_LABELS), [bars], y_title="uur"),
        "three_zones": shares,
        "distribution": DISTRIBUTION_LABELS[three_zone.classify_distribution(shares)],
    }


def monthly_zone_chart(workouts: list[AnalysisWorkout]) -> dict:
    """Stacked bars: hours per zone per month, measured heart rate only."""
    per_month: dict[date, list[float]] = defaultdict(lambda: [0.0] * ZONE_COUNT)
    for workout in workouts:
        month = workout.day.replace(day=1)
        for index, seconds in enumerate(workout.time_in_zones_s):
            per_month[month][index] += seconds / SECONDS_PER_HOUR
    months = sorted(per_month)
    datasets = [
        dataset(label, [round(per_month[m][index], 2) for m in months], ZONE_COLORS[index])
        for index, label in enumerate(ZONE_LABELS)
    ]
    labels = [month_label(m) for m in months]
    title = "Gemeten tijd per zone per maand"
    return chart("bar", title, labels, datasets, y_title="uur", stacked=True)


def zone_model_text(limits_pct: tuple[float, ...], method: str) -> str:
    """'50–60–70–80–90–100 % van HRmax'."""
    limits = "–".join(f"{limit:g}" for limit in limits_pct)
    return f"{limits} {METHOD_LABELS[method]}"


def zone_models_text(zone_models: list[ZoneModel]) -> str:
    """The zone model of the accounts; when they differ, each of them."""
    texts = [zone_model_text(zones.limits_pct, zones.method) for zones in zone_models]
    return texts[0] if len(texts) == 1 else "per account anders: " + "; ".join(texts)


def karvonen_fallbacks(workouts: list[AnalysisWorkout], zone_models: list[ZoneModel]) -> int:
    """Workouts zoned on %HRmax while Karvonen was chosen: the profile had no resting HR."""
    if not zone_models or any(zones.method != ZONES_ON_KARVONEN for zones in zone_models):
        return 0
    return sum(workout.zone_method == ZONES_ON_HR_MAX for workout in workouts)


def build(inputs: TabInputs) -> dict:
    """Measured and estimated zone time, and the zone model used."""
    measured = with_zones(inputs.in_period, "heart_rate")
    estimated = with_zones(inputs.in_period, "speed_model")
    zone_models = inputs.zone_models or [inputs.settings.zones]
    return {
        "karvonen_fallbacks": karvonen_fallbacks(measured, zone_models),
        "measured": zone_block(measured, "Gemeten: uren per hartslagzone"),
        "estimated": zone_block(estimated, "Geschat uit snelheid en helling: uren per zone"),
        "monthly_chart": monthly_zone_chart(measured),
        "zone_model": zone_models_text(zone_models),
    }
