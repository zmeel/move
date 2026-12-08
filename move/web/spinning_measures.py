"""The chart of all joint sessions on the spinning page: TRIMP or Suunto PTE, a point per person.

Points are open circles, so a point behind another one stays visible. The points of the
session compared above the chart are larger and get a highlight colour; a click on a point
opens that session. A selector on the page switches between the TRIMP and the PTE chart.
"""

from dataclasses import dataclass
from zoneinfo import ZoneInfo

from move.analysis.sport_summary import TRIMP_OUTLIER_ABOVE
from move.importer.summary import PTE_MAX
from move.web.analyses.charts import chart, dataset
from move.web.spinning_page import Pair, pair_key

HIGHLIGHT_COLOR = "#1f2933"  # dark slate: stands out from every person colour
POINT_RADIUS = 3
HIGHLIGHT_RADIUS = 6
MS_PER_S = 1000


@dataclass(frozen=True)
class SessionMeasure:
    """A value per workout to plot: its key and label, the highest value shown, the decimals."""

    key: str
    label: str
    max_plotted: float
    decimals: int


TRIMP = SessionMeasure("trimp", "TRIMP", TRIMP_OUTLIER_ABOVE, 1)  # higher values are outliers
PTE = SessionMeasure("pte", "PTE", PTE_MAX, 1)


@dataclass(frozen=True)
class SessionChartInput:
    """The joint sessions (newest first), who rode them and which session is compared."""

    pairs: list[Pair]
    names: dict[int | None, str]
    colors: dict[str, str]
    chosen_key: str | None


def session_time_ms(pair: Pair) -> int:
    """The start of the session as a JavaScript timestamp (ms since 1970, UTC)."""
    return round(min(workout.start_time for workout in pair).timestamp() * MS_PER_S)


def outlier_count(values: dict[int, float], measure: SessionMeasure) -> int:
    """How many workouts the chart leaves out because their value is above the maximum."""
    return sum(1 for value in values.values() if value > measure.max_plotted)


def plotted_value(value: float | None, measure: SessionMeasure) -> float | None:
    """The rounded value, or None when it is missing or above the maximum."""
    if value is None or value > measure.max_plotted:
        return None
    return round(value, measure.decimals)


def person_points(
    pairs: list[Pair], person: int | None, values: dict[int, float], measure: SessionMeasure
) -> list:
    """The person's value per session as {x, y}; y is None without a value or above the max."""
    points = []
    for pair in pairs:
        workout_id = next((each.workout_id for each in pair if each.owner == person), None)
        value = values.get(workout_id) if workout_id is not None else None
        points.append({"x": session_time_ms(pair), "y": plotted_value(value, measure)})
    return points


def person_series(data: SessionChartInput, person: int | None, points: list) -> dict:
    """Open circles in the person's colour; the chosen session large and highlighted."""
    name = data.names[person]
    chosen = [pair_key(pair) == data.chosen_key for pair in reversed(data.pairs)]
    return dataset(
        name,
        points,
        data.colors[name],
        point_colors=[HIGHLIGHT_COLOR if is_chosen else data.colors[name] for is_chosen in chosen],
        point_sizes=[HIGHLIGHT_RADIUS if is_chosen else POINT_RADIUS for is_chosen in chosen],
        hollow=True,
    )


def session_chart(
    data: SessionChartInput, values: dict[int, float], measure: SessionMeasure, zone: ZoneInfo
) -> dict:
    """The measure of each person per joint session against the date of the session."""
    pairs = list(reversed(data.pairs))
    people = sorted({workout.owner for pair in pairs for workout in pair}, key=data.names.get)
    datasets = [
        person_series(data, person, person_points(pairs, person, values, measure))
        for person in people
    ]
    title = f"{measure.label} per gezamenlijke sessie"
    spec = chart("scatter", title, None, datasets, y_title=measure.label)
    links = [f"/spinning?session={pair_key(pair)}" for pair in pairs]
    return {**spec, "x_dates": True, "time_zone": zone.key, "links": links}
