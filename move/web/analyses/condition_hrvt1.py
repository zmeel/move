"""Threshold heart rates per workout on the Condition tab: HRVT1 from DFA alpha1 (Move's own
estimate) and the aerobic and anaerobic threshold that Suunto ZoneSense wrote in the FIT file.

One series per sport, because the threshold heart rate differs between sports (cycling usually
lies lower than walking or running). A point links to its workout.
"""

from collections.abc import Callable

from move.config import get_settings
from move.db.queries.analysis_data import AnalysisWorkout
from move.web.analyses.charts import chart, dataset
from move.web.sport_colors import DEFAULT_SPORT_COLOR, SPORT_COLORS

MS_PER_S = 1000
ValueOf = Callable[[AnalysisWorkout], float | None]


def sport_series(label: str, workouts: list[AnalysisWorkout], value_of: ValueOf, **extra) -> dict:
    """The points of one sport that have a value: x is the start in ms since 1970."""
    chosen = [w for w in workouts if value_of(w)]
    points = [
        {"x": round(w.start_time.timestamp() * MS_PER_S), "y": round(value_of(w))} for w in chosen
    ]
    links = [f"/workouts/{w.id}" for w in chosen]
    color = SPORT_COLORS.get(chosen[0].sport_code, DEFAULT_SPORT_COLOR) if chosen else ""
    return dataset(label, points, color, links=links, **extra)


def sports_with(workouts: list[AnalysisWorkout], value_of: ValueOf) -> list[tuple[str, list]]:
    """(sport name, its workouts) for every sport with at least one value, by name."""
    names = sorted({w.sport_name for w in workouts if value_of(w)})
    return [(name, [w for w in workouts if w.sport_name == name]) for name in names]


def dated_scatter(title: str, datasets: list[dict]) -> dict | None:
    """A scatter of bpm against the date; None without points."""
    if not any(series["data"] for series in datasets):
        return None
    spec = chart("scatter", title, None, datasets, y_title="bpm")
    return {**spec, "x_dates": True, "time_zone": get_settings().display_timezone}


def hrvt1_of(workout: AnalysisWorkout) -> float | None:
    """Move's HRVT1 of the workout."""
    return workout.hrvt1_bpm


def aerobic_of(workout: AnalysisWorkout) -> float | None:
    """Suunto's aerobic threshold of the workout."""
    return workout.suunto_aerobic_threshold_bpm


def anaerobic_of(workout: AnalysisWorkout) -> float | None:
    """Suunto's anaerobic threshold of the workout."""
    return workout.suunto_anaerobic_threshold_bpm


def hrvt1_chart(workouts: list[AnalysisWorkout]) -> dict | None:
    """Move's HRVT1 per workout, a series per sport; None when no workout shows it."""
    datasets = [
        sport_series(name, group, hrvt1_of) for name, group in sports_with(workouts, hrvt1_of)
    ]
    return dated_scatter("HRVT1 uit DFA-α1 (schatting)", datasets)


def suunto_thresholds_chart(workouts: list[AnalysisWorkout]) -> dict | None:
    """Suunto's aerobic (filled) and anaerobic (open) threshold per workout, per sport."""
    aerobic = [
        sport_series(f"{name}: aeroob", group, aerobic_of)
        for name, group in sports_with(workouts, aerobic_of)
    ]
    anaerobic = [
        sport_series(f"{name}: anaeroob", group, anaerobic_of, hollow=True)
        for name, group in sports_with(workouts, anaerobic_of)
    ]
    return dated_scatter("Drempels volgens Suunto ZoneSense", aerobic + anaerobic)
