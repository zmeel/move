"""DFA alpha1 of both riders of a joint spinning session, on one clock-time axis.

Two charts: Move's alpha1 per two-minute window (dfa_windows.py, each window at its middle), with
the threshold levels of each rider, and Suunto's own ddfa from the watch, averaged per 30 s.
Windows without alpha1 (unstable heart rate, artefacts) stay gaps in the line.
"""

import math
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from move.analysis.dfa_summary import Alpha1Levels
from move.analysis.dfa_windows import STEP_S, dfa_windows
from move.analysis.heart_rate_comparison import grid_averages
from move.db.queries.dfa import rr_intervals
from move.db.queries.spinning import ddfa_samples
from move.metrics.dfa_job import levels_for_workout
from move.web.analyses.charts import REFERENCE_COLOR, chart, dataset
from move.web.spinning_page import TimeGrid, clock_labels
from move.web.spinning_riders import Rider
from move.web.workout_dfa_view import level_text

ALPHA1_DECIMALS = 3
DDFA_DECIMALS = 2
ALPHA1_POINT_RADIUS = 2


@dataclass(frozen=True)
class RiderDfa:
    """One rider's alpha1 windows and Suunto ddfa samples; offsets count from the session start."""

    name: str
    color: str
    alpha1_offsets_s: list[float]
    alpha1: list[float | None]
    ddfa_offsets_s: list[float]
    ddfa: list[float]
    levels: Alpha1Levels


def load_rider_dfa(session: Session, rider: Rider, start: datetime, zone: ZoneInfo) -> RiderDfa:
    """alpha1 from the RR intervals (the first beat at the workout start), ddfa from the samples."""
    workout = rider.workout
    windows = dfa_windows(rr_intervals(session, workout.id))
    workout_offset_s = (workout.start_time - start).total_seconds()
    samples = ddfa_samples(session, workout.id)
    return RiderDfa(
        name=rider.name,
        color=rider.color,
        alpha1_offsets_s=[workout_offset_s + window.middle_s for window in windows],
        alpha1=[window.alpha1 for window in windows],
        ddfa_offsets_s=[(sample.ts - start).total_seconds() for sample in samples],
        ddfa=[sample.ddfa for sample in samples],
        levels=levels_for_workout(session, workout.id, zone),
    )


def window_grid(grid: TimeGrid) -> TimeGrid:
    """The session in slots of 30 s, one per alpha1 window."""
    return TimeGrid(grid.start, STEP_S, math.ceil(grid.point_count * grid.step_s / STEP_S))


def slot_values(
    offsets_s: list[float], values: list[float | None], labels: list[str]
) -> list[float | None]:
    """The mean value per 30-second slot (one alpha1 window, or 30 ddfa samples)."""
    return grid_averages(offsets_s, values, STEP_S, len(labels))


def rounded(values: list[float | None], decimals: int) -> list[float | None]:
    """Values rounded for the page."""
    return [None if value is None else round(value, decimals) for value in values]


def level_lines(riders: list[RiderDfa], count: int) -> list[dict]:
    """Dashed lines at the alpha1 levels: grey when both riders share them, else per rider."""
    if len({rider.levels for rider in riders}) == 1:
        owners = [("", REFERENCE_COLOR, riders[0].levels)]
    else:
        owners = [(f" {rider.name}", rider.color, rider.levels) for rider in riders]
    lines = []
    for suffix, color, levels in owners:
        for kind, value in (("Aerobe", levels.aerobic), ("Anaerobe", levels.anaerobic)):
            label = f"{kind} drempel{suffix} ({level_text(value)})"
            lines.append(dataset(label, [value] * count, color, dashed=True))
    return lines


def alpha1_chart(riders: list[RiderDfa], labels: list[str]) -> dict:
    """alpha1 per window of each rider, with gaps for windows without alpha1."""
    series = [
        dataset(
            rider.name,
            rounded(slot_values(rider.alpha1_offsets_s, rider.alpha1, labels), ALPHA1_DECIMALS),
            rider.color,
            point_sizes=ALPHA1_POINT_RADIUS,
            gaps=True,
        )
        for rider in riders
    ]
    title = "DFA-α1 per venster van 2 minuten (Move)"
    return chart("line", title, labels, series + level_lines(riders, len(labels)), y_title="α1")


def ddfa_chart(riders: list[RiderDfa], labels: list[str]) -> dict:
    """Suunto's ddfa of each rider, averaged per 30 s."""
    series = [
        dataset(
            rider.name,
            rounded(slot_values(rider.ddfa_offsets_s, rider.ddfa, labels), DDFA_DECIMALS),
            rider.color,
        )
        for rider in riders
    ]
    return chart("line", "ddfa van het horloge (Suunto), per 30 s", labels, series, y_title="ddfa")


def spinning_dfa_context(
    session: Session, riders: list[Rider], grid: TimeGrid, zone: ZoneInfo
) -> dict:
    """Both DFA charts, and whether there is anything to show in them."""
    loaded = [load_rider_dfa(session, rider, grid.start, zone) for rider in riders]
    windows = window_grid(grid)
    labels = clock_labels(windows, zone)
    return {
        "alpha1_chart": alpha1_chart(loaded, labels),
        "ddfa_chart": ddfa_chart(loaded, labels),
        "has_alpha1": any(value is not None for rider in loaded for value in rider.alpha1),
        "has_ddfa": any(rider.ddfa for rider in loaded),
    }
