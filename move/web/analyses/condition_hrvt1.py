"""HRVT1 per workout on the Condition tab: the heart rate where DFA alpha1 crosses 0.75.

One series per sport, because the threshold heart rate differs between sports (cycling usually
lies lower than walking or running). A point links to its workout.
"""

from move.config import get_settings
from move.db.queries.analysis_data import AnalysisWorkout
from move.web.analyses.charts import chart, dataset
from move.web.sport_colors import DEFAULT_SPORT_COLOR, SPORT_COLORS

MS_PER_S = 1000
HRVT1_DECIMALS = 0


def sport_series(sport_name: str, sport_code: str, workouts: list[AnalysisWorkout]) -> dict:
    """The HRVT1 points of one sport: x is the start in ms since 1970."""
    points = [
        {"x": round(w.start_time.timestamp() * MS_PER_S), "y": round(w.hrvt1_bpm, HRVT1_DECIMALS)}
        for w in workouts
    ]
    links = [f"/workouts/{w.id}" for w in workouts]
    color = SPORT_COLORS.get(sport_code, DEFAULT_SPORT_COLOR)
    return dataset(sport_name, points, color, links=links)


def hrvt1_chart(workouts: list[AnalysisWorkout]) -> dict | None:
    """A scatter of HRVT1 against the date, per sport; None when no workout shows it."""
    with_hrvt1 = [w for w in workouts if w.hrvt1_bpm]
    if not with_hrvt1:
        return None
    sports = sorted({(w.sport_name, w.sport_code) for w in with_hrvt1})
    datasets = [
        sport_series(name, code, [w for w in with_hrvt1 if w.sport_code == code])
        for name, code in sports
    ]
    spec = chart("scatter", "HRVT1 uit DFA-α1 (schatting)", None, datasets, y_title="bpm")
    return {**spec, "x_dates": True, "time_zone": get_settings().display_timezone}
