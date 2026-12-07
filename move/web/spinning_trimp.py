"""The TRIMP chart of the spinning page: every joint session over time, a point per person.

Points are open circles, so a point behind another one stays visible. The points of the
session compared above the chart are larger and get a highlight colour; a click on a point
opens that session.
"""

from dataclasses import dataclass
from zoneinfo import ZoneInfo

from move.analysis.sport_summary import TRIMP_OUTLIER_ABOVE
from move.web.analyses.charts import chart, dataset
from move.web.spinning_page import Pair, pair_key

HIGHLIGHT_COLOR = "#1f2933"  # dark slate: stands out from every person colour
POINT_RADIUS = 3
HIGHLIGHT_RADIUS = 6
TRIMP_DECIMALS = 1
MAX_PLOTTED_TRIMP = TRIMP_OUTLIER_ABOVE  # higher values squash the other points
MS_PER_S = 1000


@dataclass(frozen=True)
class TrimpChartInput:
    """The joint sessions (newest first), who rode them and the TRIMP of each workout."""

    pairs: list[Pair]
    names: dict[int | None, str]
    colors: dict[str, str]
    trimps: dict[int, float]
    chosen_key: str | None


def session_time_ms(pair: Pair) -> int:
    """The start of the session as a JavaScript timestamp (ms since 1970, UTC)."""
    return round(min(workout.start_time for workout in pair).timestamp() * MS_PER_S)


def is_outlier(trimp: float) -> bool:
    """A TRIMP above 200 is left out of the chart."""
    return trimp > MAX_PLOTTED_TRIMP


def outlier_count(trimps: dict[int, float]) -> int:
    """How many workouts the chart leaves out because their TRIMP is above 200."""
    return sum(1 for trimp in trimps.values() if is_outlier(trimp))


def person_points(pairs: list[Pair], person: int | None, trimps: dict[int, float]) -> list:
    """The person's TRIMP per session as {x, y}; y is None without TRIMP or above 200."""
    points = []
    for pair in pairs:
        workout_id = next((each.workout_id for each in pair if each.owner == person), None)
        trimp = trimps.get(workout_id) if workout_id is not None else None
        y_value = None if trimp is None or is_outlier(trimp) else round(trimp, TRIMP_DECIMALS)
        points.append({"x": session_time_ms(pair), "y": y_value})
    return points


def person_series(data: TrimpChartInput, pairs: list[Pair], person: int | None) -> dict:
    """Open circles in the person's colour; the chosen session large and highlighted."""
    name = data.names[person]
    chosen = [pair_key(pair) == data.chosen_key for pair in pairs]
    return dataset(
        name,
        person_points(pairs, person, data.trimps),
        data.colors[name],
        point_colors=[HIGHLIGHT_COLOR if is_chosen else data.colors[name] for is_chosen in chosen],
        point_sizes=[HIGHLIGHT_RADIUS if is_chosen else POINT_RADIUS for is_chosen in chosen],
        hollow=True,
    )


def trimp_chart(data: TrimpChartInput, zone: ZoneInfo) -> dict:
    """Banister TRIMP of each person per joint session against the date of the session."""
    pairs = list(reversed(data.pairs))
    people = sorted({workout.owner for pair in pairs for workout in pair}, key=data.names.get)
    datasets = [person_series(data, pairs, person) for person in people]
    spec = chart("scatter", "TRIMP per gezamenlijke sessie", None, datasets, y_title="TRIMP")
    links = [f"/spinning?session={pair_key(pair)}" for pair in pairs]
    return {**spec, "x_dates": True, "time_zone": zone.key, "links": links}
