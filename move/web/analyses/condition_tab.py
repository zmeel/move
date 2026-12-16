"""Tab Condition (SPEC 8.5): VO2max, HRVT1, walking and cycling per month, spinning, resting HR."""

from collections import defaultdict
from collections.abc import Callable
from datetime import date

from move.analysis.statistics import linear_trend_per_day
from move.db.queries.analysis_data import AnalysisWorkout
from move.web.analyses.charts import chart, dataset, day_label, month_label
from move.web.analyses.condition_hrvt1 import hrvt1_chart, suunto_thresholds_chart
from move.web.analyses.inputs import TabInputs

MS_TO_KMH = 3.6
METRES_PER_KM = 1000
DAYS_PER_YEAR = 365.25
LINE_COLOR = "#0b6e4f"
SECOND_COLOR = "#1565c0"


def vo2max_chart(workouts: list[AnalysisWorkout]) -> tuple[dict, float | None]:
    """The Suunto VO2max per workout, and its trend per year."""
    points = [(w.day, w.vo2max) for w in workouts if w.vo2max]
    labels = [day_label(day) for day, _ in points]
    values = [round(value, 1) for _, value in points]
    days = [(day - points[0][0]).days for day, _ in points] if points else []
    slope = linear_trend_per_day(days, values)
    trend = None if slope is None else slope * DAYS_PER_YEAR
    title = "VO2max volgens Suunto"
    vo2max = dataset("VO2max", values, LINE_COLOR)
    return chart("line", title, labels, [vo2max], y_title="ml/kg/min"), trend


def per_month(
    workouts: list[AnalysisWorkout], value: Callable[[AnalysisWorkout], float | None]
) -> dict[date, list[tuple[float, float]]]:
    """Known values per month, each with the duration of its workout as weight."""
    values: dict[date, list[tuple[float, float]]] = defaultdict(list)
    for workout in workouts:
        number = value(workout)
        if number is not None:
            values[workout.day.replace(day=1)].append((number, workout.duration_s))
    return values


def weighted_mean(pairs: list[tuple[float, float]]) -> float:
    """Mean of the values weighted by duration; a plain mean when no duration is known."""
    total_s = sum(duration_s for _, duration_s in pairs)
    if total_s <= 0:
        return sum(number for number, _ in pairs) / len(pairs)
    return sum(number * duration_s for number, duration_s in pairs) / total_s


def mean_per_month(values: dict[date, list[tuple[float, float]]]) -> dict[date, float]:
    """Duration-weighted average of each month: a two-hour ride counts more than a short one."""
    return {month: weighted_mean(pairs) for month, pairs in values.items()}


def sum_per_month(values: dict[date, list[tuple[float, float]]]) -> dict[date, float]:
    """Total of the values in each month."""
    return {month: sum(number for number, _ in pairs) for month, pairs in values.items()}


def month_chart(title: str, values: dict[date, float], unit: str, color: str) -> dict:
    """One line through a value per month."""
    months = sorted(values)
    line = dataset(unit, [round(values[month], 2) for month in months], color)
    return chart("line", title, [month_label(month) for month in months], [line], y_title=unit)


def kmh(speed_ms: float | None) -> float | None:
    """m/s to km/h."""
    return None if speed_ms is None else speed_ms * MS_TO_KMH


def walking_charts(workouts: list[AnalysisWorkout]) -> list[dict]:
    """Grade-corrected speed and distance per month."""
    walks = [w for w in workouts if w.sport_code == "walking"]
    flat = mean_per_month(per_month(walks, lambda w: kmh(w.flat_speed_ms)))
    km = sum_per_month(per_month(walks, lambda w: (w.distance_m or 0) / METRES_PER_KM))
    return [
        month_chart("Wandelen: hellingsgecorrigeerde snelheid", flat, "km/u", LINE_COLOR),
        month_chart("Wandelen: afstand per maand", km, "km", SECOND_COLOR),
    ]


def cycling_charts(workouts: list[AnalysisWorkout]) -> list[dict]:
    """Average speed and modelled power per month (power is an indication)."""
    rides = [w for w in workouts if w.sport_code == "cycling"]
    speed = mean_per_month(per_month(rides, lambda w: kmh(w.avg_speed_ms)))
    power = mean_per_month(per_month(rides, lambda w: w.estimated_power_w))
    return [
        month_chart("Fietsen: gemiddelde snelheid", speed, "km/u", LINE_COLOR),
        month_chart("Fietsen: geschat vermogen (indicatie)", power, "W", SECOND_COLOR),
    ]


def indoor_chart(workouts: list[AnalysisWorkout]) -> dict:
    """Average heart rate per spinning session."""
    sessions = [w for w in workouts if w.sport_code == "indoor_cycling" and w.avg_hr]
    labels = [day_label(w.day) for w in sessions]
    heart_rate = dataset("bpm", [w.avg_hr for w in sessions], "#c62828")
    return chart(
        "line", "Spinnen: gemiddelde hartslag per sessie", labels, [heart_rate], y_title="bpm"
    )


def spinning_rows(workouts: list[AnalysisWorkout]) -> list[dict]:
    """Per spinning session, newest first: average heart rate and the share of time per zone."""
    rows = []
    for workout in reversed(workouts):
        if workout.sport_code != "indoor_cycling" or not workout.time_in_zones_s:
            continue
        total_s = sum(workout.time_in_zones_s) or 1.0
        shares = [seconds / total_s for seconds in workout.time_in_zones_s]
        rows.append(
            {"id": workout.id, "day": workout.day, "avg_hr": workout.avg_hr, "shares": shares}
        )
    return rows


def resting_chart(points: list[tuple[date, int]]) -> dict | None:
    """Resting heart rate per profile, if there are at least two."""
    if len(points) < 2:
        return None
    resting = dataset("bpm", [value for _, value in points], LINE_COLOR)
    labels = [day_label(day) for day, _ in points]
    return chart("line", "Rusthartslag (uit de profielen)", labels, [resting], y_title="bpm")


def build(inputs: TabInputs) -> dict:
    """All condition charts for the period."""
    workouts = inputs.in_period
    vo2max, trend = vo2max_chart(workouts)
    efficiency = [
        w
        for w in workouts
        if w.intensity_source == "heart_rate" and (w.avg_speed_ms or w.best_power_w)
    ]
    return {
        "vo2max_chart": vo2max,
        "vo2max_trend": trend,
        "hrvt1_chart": hrvt1_chart(workouts),
        "suunto_thresholds_chart": suunto_thresholds_chart(workouts),
        "charts": [*walking_charts(workouts), *cycling_charts(workouts), indoor_chart(workouts)],
        "spinning": spinning_rows(workouts),
        "resting_chart": resting_chart(inputs.resting_heart_rates),
        "efficiency_count": len(efficiency),
    }
