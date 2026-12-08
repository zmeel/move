"""The comparison table of the spinning page: per rider a figure, and the difference.

The difference is the second rider minus the first; physiological figures are relative to
each rider's own HRmax, so two people of different age and fitness compare fairly.
"""

from collections.abc import Callable
from dataclasses import dataclass

from move.analysis import heart_rate_comparison as compare
from move.web.formatting import EMPTY, duration_text, dutch_decimal
from move.web.spinning_riders import Rider

S_PER_HOUR = 3600
BEST_WINDOW_S = 300  # the hardest 5 minutes
SLOT_S = 5  # slots for the hardest 5 minutes: 60 per window
MINUS = "−"

Measure = Callable[[Rider], float | None]
Show = Callable[[float], str]


@dataclass(frozen=True)
class ComparisonRow:
    """A figure of every rider, the difference (second − first) and what it means.

    Differences between two percentages are in percentage points.
    """

    label: str
    texts: list[str]
    difference: str
    explanation: str = ""


def bpm_text(bpm: float) -> str:
    """'142 bpm'."""
    return f"{round(bpm)} bpm"


def percent_text(percent: float) -> str:
    """'78 %'."""
    return f"{round(percent)} %"


def percentage_points_text(points: float) -> str:
    """'3 %-punt': the difference between two percentages."""
    return f"{round(points)} %-punt"


def one_decimal_percent_text(percent: float) -> str:
    """'4,2 %'."""
    return f"{dutch_decimal(percent, 1)} %"


def whole_text(value: float) -> str:
    """'85'."""
    return str(round(value))


def kcal_text(kcal: float) -> str:
    """'450 kcal'."""
    return f"{round(kcal)} kcal"


def hours_text(hours: float) -> str:
    """'18 u'."""
    return f"{round(hours)} u"


def signed(show: Show) -> Show:
    """Show a difference with its sign: '+5 bpm', '−3 %' or '±0 bpm'."""

    def show_signed(value: float) -> str:
        sign = "+" if value > 0 else MINUS if value < 0 else "±"
        return sign + show(abs(value))

    return show_signed


def own_offsets_s(rider: Rider) -> list[float]:
    """Offsets from the rider's own start, for figures about their own workout."""
    lead_in_s = rider.offsets_s[0] if rider.offsets_s else 0.0
    return [offset_s - lead_in_s for offset_s in rider.offsets_s]


def mean_bpm(rider: Rider) -> float | None:
    """The mean of all heart rate samples."""
    return compare.mean_or_none(rider.heart_rates)


def max_bpm(rider: Rider) -> float | None:
    """The highest heart rate sample."""
    return max((hr for hr in rider.heart_rates if hr is not None), default=None)


def of_max(measure: Measure) -> Measure:
    """The same figure as % of the rider's HRmax."""

    def relative(rider: Rider) -> float | None:
        value = measure(rider)
        if value is None or rider.hr_max is None:
            return None
        return compare.percent_of_max([value], rider.hr_max.bpm)[0]

    return relative


def hardest_five_minutes(rider: Rider) -> float | None:
    """The highest mean heart rate over 5 minutes, in bpm (from 5-second slots)."""
    offsets = own_offsets_s(rider)
    slots = int(rider.workout.duration_s // SLOT_S) + 1
    curve = compare.grid_averages(offsets, rider.heart_rates, SLOT_S, slots)
    return compare.best_window_mean(curve, BEST_WINDOW_S // SLOT_S)


def drift(rider: Rider) -> float | None:
    """Cardiovascular drift of the rider's own workout."""
    return compare.heart_rate_drift_pct(
        own_offsets_s(rider), rider.heart_rates, rider.workout.duration_s
    )


def trimp(rider: Rider) -> float | None:
    """Banister TRIMP as the metrics stored it."""
    return rider.trimp


def peak_training_effect(rider: Rider) -> float | None:
    """Suunto's Peak Training Effect (Firstbeat, 1.0-5.0)."""
    return rider.workout.suunto_pte


def one_decimal_text(value: float) -> str:
    """'3,4'."""
    return dutch_decimal(value, 1)


def energy_kcal(rider: Rider) -> float | None:
    """Energy according to Suunto."""
    return rider.workout.energy_kcal


def recovery_hours(rider: Rider) -> float | None:
    """Recovery time according to Suunto, in hours."""
    seconds = rider.workout.suunto_recovery_time_s
    return None if seconds is None else seconds / S_PER_HOUR


ROWS: tuple[tuple[str, Measure, Show, Show | None, str], ...] = (
    ("Duur", lambda rider: rider.workout.duration_s, duration_text, duration_text, ""),
    ("Gemiddelde hartslag", mean_bpm, bpm_text, bpm_text, ""),
    ("Hoogste hartslag", max_bpm, bpm_text, bpm_text, ""),
    ("HRmax", lambda rider: rider.hr_max.bpm if rider.hr_max else None, bpm_text, bpm_text, ""),
    (
        "Gemiddeld % van HRmax",
        of_max(mean_bpm),
        percent_text,
        percentage_points_text,
        "Hoe zwaar de les voor ieder was, gemeten aan de eigen maximale hartslag.",
    ),
    ("Hoogste % van HRmax", of_max(max_bpm), percent_text, percentage_points_text, ""),
    (
        "Zwaarste 5 minuten",
        of_max(hardest_five_minutes),
        percent_text,
        percentage_points_text,
        "Hoogste gemiddelde hartslag over 5 minuten achter elkaar, als % van HRmax.",
    ),
    (
        "Hartslagdrift",
        drift,
        signed(one_decimal_percent_text),
        None,
        "Gemiddelde hartslag in de 2e helft t.o.v. de 1e helft. Een hogere waarde wijst op "
        "vermoeidheid, warmte of te weinig drinken (Coyle & González-Alonso, 2001).",
    ),
    (
        "Belasting (TRIMP)",
        trimp,
        whole_text,
        whole_text,
        "Banister-TRIMP: tijd × intensiteit op de eigen hartslagreserve.",
    ),
    (
        "Trainingseffect (PTE)",
        peak_training_effect,
        one_decimal_text,
        one_decimal_text,
        "Peak Training Effect van Suunto (1–5): hoe zwaar het zwaarste moment was.",
    ),
    ("Energie volgens Suunto", energy_kcal, kcal_text, kcal_text, ""),
    ("Hersteltijd volgens Suunto", recovery_hours, hours_text, hours_text, ""),
)


def difference_text(values: list[float | None], show_difference: Show | None) -> str:
    """Second − first with its sign, or '' when one is missing or the row has none."""
    if show_difference is None or len(values) != 2 or None in values:
        return ""
    return signed(show_difference)(values[1] - values[0])


def comparison_rows(riders: list[Rider]) -> list[ComparisonRow]:
    """Every row of the table, for the riders in page order."""
    rows = []
    for label, measure, show, show_difference, explanation in ROWS:
        values = [measure(rider) for rider in riders]
        texts = [EMPTY if value is None else show(value) for value in values]
        difference = difference_text(values, show_difference)
        rows.append(ComparisonRow(label, texts, difference, explanation))
    return rows
