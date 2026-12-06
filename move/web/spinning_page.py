"""The spinning page: two workouts of one joint session side by side.

Both heart rate curves share one time grid (clock time of the session), once in bpm and once
as % of each rider's own HRmax, followed by a table of comparisons and the time per zone.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from move.analysis import heart_rate_comparison as compare
from move.analysis.joint_sessions import TimedWorkout
from move.analysis.statistics import pearson_correlation
from move.web.analyses.charts import MONTH_NAMES, chart, dataset
from move.web.formatting import EMPTY, dutch_decimal
from move.web.spinning_comparison import comparison_rows
from move.web.spinning_riders import Rider
from move.web.workout_zones import ZoneRow

MAX_CHART_POINTS = 600
MIN_STEP_S = 5
CURVE_DECIMALS = 1


@dataclass(frozen=True)
class TimeGrid:
    """Time slots from the earliest start to the latest end of the session."""

    start: datetime
    step_s: int
    point_count: int


def time_grid(first: TimedWorkout, second: TimedWorkout) -> TimeGrid:
    """At most 600 slots of at least 5 seconds over the whole session."""
    start = min(first.start_time, second.start_time)
    end = max(first.end_time, second.end_time)
    duration_s = max((end - start).total_seconds(), 1.0)
    step_s = max(MIN_STEP_S, math.ceil(duration_s / MAX_CHART_POINTS))
    return TimeGrid(start, step_s, math.ceil(duration_s / step_s))


def clock_labels(grid: TimeGrid, zone: ZoneInfo) -> list[str]:
    """The local clock time of each slot, e.g. '19:05'."""
    return [
        (grid.start + timedelta(seconds=index * grid.step_s)).astimezone(zone).strftime("%H:%M")
        for index in range(grid.point_count)
    ]


def absolute_curve(rider: Rider, grid: TimeGrid) -> list[float | None]:
    """Heart rate in bpm per slot."""
    return compare.grid_averages(rider.offsets_s, rider.heart_rates, grid.step_s, grid.point_count)


def relative_curve(rider: Rider, grid: TimeGrid) -> list[float | None]:
    """Heart rate as % of the rider's HRmax per slot (empty without HRmax)."""
    if rider.hr_max is None:
        return [None] * grid.point_count
    return compare.percent_of_max(absolute_curve(rider, grid), rider.hr_max.bpm)


def rounded(values: list[float | None]) -> list[float | None]:
    """Values with one decimal: enough for a tooltip, small to send."""
    return [None if value is None else round(value, CURVE_DECIMALS) for value in values]


def heart_rate_chart(
    riders: list[Rider], grid: TimeGrid, labels: list[str], relative: bool
) -> dict:
    """One line per rider, in bpm or as % of their own HRmax."""
    curve: Callable[[Rider, TimeGrid], list[float | None]]
    curve = relative_curve if relative else absolute_curve
    datasets = [dataset(rider.name, rounded(curve(rider, grid)), rider.color) for rider in riders]
    title = "Hartslag als % van de eigen HRmax" if relative else "Hartslag"
    return chart("line", title, labels, datasets, y_title="% HRmax" if relative else "bpm")


def curve_correlation(riders: list[Rider], grid: TimeGrid) -> float | None:
    """Pearson r of the two curves: do the heart rates rise and fall together?"""
    first, second = (absolute_curve(rider, grid) for rider in riders)
    return pearson_correlation(*compare.paired_values(first, second))


STRONG_CORRELATION = 0.7  # common rules of thumb for Pearson's r
MODERATE_CORRELATION = 0.4
WEEKDAY_NAMES = ("ma", "di", "wo", "do", "vr", "za", "zo")
S_PER_MIN = 60
Pair = tuple[TimedWorkout, TimedWorkout]


@dataclass(frozen=True)
class ZoneComparisonRow:
    """One heart rate zone: the minutes and share of every rider (each with their own zones)."""

    label: str
    texts: list[str]


def zone_cell(row: ZoneRow) -> str:
    """'12 min · 25 %'."""
    return f"{round(row.duration_s / S_PER_MIN)} min · {round(row.share * 100)} %"


def zone_comparison(riders: list[Rider]) -> list[ZoneComparisonRow]:
    """Rows per zone; a rider without zones gets dashes (the reason is shown below)."""
    with_zones = [rider.zones.rows for rider in riders if rider.zones.rows]
    if not with_zones:
        return []
    return [
        ZoneComparisonRow(
            row.label,
            [zone_cell(rider.zones.rows[index]) if rider.zones.rows else EMPTY for rider in riders],
        )
        for index, row in enumerate(with_zones[0])
    ]


def correlation_text(correlation: float | None) -> str:
    """Pearson's r with what it means for riding together."""
    if correlation is None:
        return ""
    if correlation >= STRONG_CORRELATION:
        meaning = "jullie hartslagen gingen vrijwel gelijk op en neer"
    elif correlation >= MODERATE_CORRELATION:
        meaning = "jullie hartslagen volgden elkaar redelijk"
    else:
        meaning = "jullie hartslagen gingen weinig gelijk op: ieder reed een eigen tempo"
    return f"r = {dutch_decimal(correlation, 2)}: {meaning}."


def ordered_pair(pair: Pair, names: dict[int | None, str]) -> Pair:
    """The two workouts in the order of the riders' names, the same as everywhere else."""
    first, second = sorted(pair, key=lambda workout: names.get(workout.owner, ""))
    return first, second


def pair_key(pair: Pair) -> str:
    """The session in the URL: the ids of both workouts, e.g. '12-34'."""
    return f"{pair[0].workout_id}-{pair[1].workout_id}"


def session_label(pair: Pair, names: dict[int | None, str], zone: ZoneInfo) -> str:
    """'di 2 dec 2026, 19:00 · Anna & Bert'."""
    start = min(workout.start_time for workout in pair).astimezone(zone)
    day = f"{WEEKDAY_NAMES[start.weekday()]} {start.day} {MONTH_NAMES[start.month - 1]}"
    people = " & ".join(names.get(workout.owner, "?") for workout in pair)
    return f"{day} {start.year}, {start:%H:%M} · {people}"


def chosen_pair(pairs: list[Pair], key: str | None) -> Pair | None:
    """The session from the URL, otherwise the newest one; None without sessions."""
    return next((pair for pair in pairs if pair_key(pair) == key), pairs[0] if pairs else None)


def spinning_context(riders: list[Rider], grid: TimeGrid, zone: ZoneInfo) -> dict:
    """The charts in bpm and % HRmax, the comparison, the zones and how alike the curves are."""
    labels = clock_labels(grid, zone)
    return {
        "riders": riders,
        "absolute_chart": heart_rate_chart(riders, grid, labels, relative=False),
        "relative_chart": heart_rate_chart(riders, grid, labels, relative=True),
        "comparison": comparison_rows(riders),
        "zone_rows": zone_comparison(riders),
        "correlation": correlation_text(curve_correlation(riders, grid)),
    }
