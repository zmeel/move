"""The spinning page: grid, session choice, correlation and comparison texts."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from move.analysis.hr_max import HrMax
from move.analysis.joint_sessions import TimedWorkout
from move.db.models import Workout
from move.web.spinning_comparison import bpm_text, comparison_rows, signed
from move.web.spinning_page import (
    chosen_pair,
    clock_labels,
    correlation_text,
    ordered_pair,
    pair_key,
    session_label,
    time_grid,
)
from move.web.spinning_riders import Rider
from move.web.workout_zones import ZoneSummary

AMSTERDAM = ZoneInfo("Europe/Amsterdam")
START = datetime(2026, 12, 1, 18, 0, tzinfo=UTC)  # a Tuesday, 19:00 in Amsterdam
FIRST = TimedWorkout(12, None, START, 3000.0)
SECOND = TimedWorkout(34, 7, START + timedelta(minutes=2), 3000.0)
NAMES = {None: "Bert", 7: "Anna"}


def test_the_grid_covers_the_whole_session_in_clock_time() -> None:
    grid = time_grid(FIRST, SECOND)
    assert grid.start == START and grid.step_s == 6  # 3120 s / 600 points → 6 s
    assert grid.point_count == 520
    assert clock_labels(grid, AMSTERDAM)[:1] == ["19:00"]


def test_sessions_are_named_and_chosen_by_both_workout_ids() -> None:
    pair = ordered_pair((FIRST, SECOND), NAMES)
    assert pair == (SECOND, FIRST)  # Anna before Bert
    assert pair_key(pair) == "34-12"
    assert session_label(pair, NAMES, AMSTERDAM) == "di 1 dec 2026, 19:00 · Anna & Bert"
    assert chosen_pair([pair], "nonsense") == pair and chosen_pair([], None) is None


def test_correlation_is_explained_in_words() -> None:
    assert correlation_text(0.82).startswith("r = 0,82: jullie hartslagen gingen vrijwel gelijk")
    assert "eigen tempo" in correlation_text(0.1)
    assert correlation_text(None) == ""


def rider(name: str, heart_rates: list[int], hr_max: int, pte: float | None = None) -> Rider:
    """A rider with samples every 60 s from the session start."""
    workout = Workout(start_time=START, duration_s=240.0, energy_kcal=300, suunto_pte=pte)
    offsets = [60.0 * index for index in range(len(heart_rates))]
    zones = ZoneSummary([])
    return Rider(
        name, "#000000", workout, offsets, heart_rates, HrMax(hr_max, "profile"), zones, 50.0
    )


def rows_by_label(riders: list[Rider]) -> dict:
    """The comparison rows of these riders by their label."""
    return {row.label: row for row in comparison_rows(riders)}


def test_comparison_shows_each_rider_and_the_difference() -> None:
    rows = rows_by_label(
        [rider("A", [140, 140, 160, 160], 200), rider("B", [130, 130, 130, 130], 160)]
    )
    assert rows["Gemiddelde hartslag"].texts == ["150 bpm", "130 bpm"]
    assert rows["Gemiddelde hartslag"].difference == "−20 bpm"
    assert rows["Gemiddeld % van HRmax"].texts == ["75 %", "81 %"]  # 150/200, 130/160
    assert rows["Gemiddeld % van HRmax"].difference == "+6 %-punt"  # 81.25 − 75
    assert (
        rows["Hartslagdrift"].texts == ["+14,3 %", "±0,0 %"]
        and rows["Hartslagdrift"].difference == ""
    )
    assert rows["Hersteltijd volgens Suunto"].texts == ["–", "–"]
    assert signed(bpm_text)(0.0) == "±0 bpm"


def test_comparison_shows_suuntos_peak_training_effect() -> None:
    rows = rows_by_label([rider("A", [140], 200, pte=2.8), rider("B", [130], 160, pte=3.4)])
    assert rows["Trainingseffect (PTE)"].texts == ["2,8", "3,4"]
    assert rows["Trainingseffect (PTE)"].difference == "+0,6"
    assert rows_by_label([rider("A", [140], 200)])["Trainingseffect (PTE)"].texts == ["–"]
