"""Suggest personal alpha1 levels for a profile: estimated from the account's DFA windows around
the thresholds Suunto ZoneSense gave in the same workouts (move/analysis/alpha1_estimate.py).

Only spinning and cycling count: DFA alpha1 is studied in continuous endurance exercise. In
strength training the heart rate comes in bursts (and with breath holding), so alpha1 there says
nothing about the thresholds; on real data it pushed the estimate from about 0.9 to 1.02.

Nothing is saved: the form is shown again with the levels filled in and how they came about.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from move.analysis.alpha1_estimate import (
    MIN_SESSIONS,
    MIN_WINDOWS_EACH_SIDE,
    LevelEstimate,
    SessionWindows,
    level_at_threshold,
)
from move.db.queries.dfa import windows_with_thresholds
from move.web.formatting import dutch_decimal
from move.web.forms import DEFAULT_ALPHA1_LEVELS, PROFILE_NUMBERS, FormResult

ESTIMATE_SPORTS = ("indoor_cycling", "cycling")
HALF_PERIOD = timedelta(days=365)  # workouts in the year before and after the start date
LEVEL_DECIMALS = 2
LEVELS = (("alpha1_aerobic", "Aerobe drempel"), ("alpha1_anaerobic", "Anaerobe drempel"))


@dataclass(frozen=True)
class Alpha1Suggestion:
    """The levels to fill in (field name to value) and one line per level on how it came about."""

    values: dict[str, float]
    lines: list[str]


def thousands(count: int) -> str:
    """A count with a Dutch thousands separator: 18.400."""
    return f"{count:,}".replace(",", ".")


def sessions_for(rows: list, column: str) -> list[SessionWindows]:
    """The workouts that have this threshold, with their windows."""
    return [
        SessionWindows(row.window_hr_bpm, row.window_alpha1, getattr(row, column))
        for row in rows
        if getattr(row, column) is not None and row.window_hr_bpm
    ]


def estimates_for(rows: list) -> dict[str, LevelEstimate]:
    """alpha1 at the aerobic and at the anaerobic threshold of Suunto."""
    return {
        "alpha1_aerobic": level_at_threshold(sessions_for(rows, "aerobic_threshold_bpm")),
        "alpha1_anaerobic": level_at_threshold(sessions_for(rows, "anaerobic_threshold_bpm")),
    }


def in_form_range(name: str, alpha1: float) -> bool:
    """True when the profile form accepts this level."""
    rule = PROFILE_NUMBERS[name]
    return rule.minimum <= alpha1 <= rule.maximum


def usable_values(estimates: dict[str, LevelEstimate]) -> dict[str, float]:
    """Estimates within the range of the form; the anaerobic level only below the aerobic one
    (or below 0.75 when the aerobic level could not be estimated), as the form demands."""
    values = {
        name: round(estimate.alpha1, LEVEL_DECIMALS)
        for name, estimate in estimates.items()
        if estimate.alpha1 is not None and in_form_range(name, estimate.alpha1)
    }
    aerobic = values.get("alpha1_aerobic", DEFAULT_ALPHA1_LEVELS["alpha1_aerobic"])
    anaerobic = values.get("alpha1_anaerobic")
    if anaerobic is not None and anaerobic >= aerobic:
        del values["alpha1_anaerobic"]
    return values


def estimate_line(label: str, estimate: LevelEstimate, value: float | None) -> str:
    """What the estimate rests on, or why there is none."""
    windows = thousands(estimate.below_count + estimate.above_count)
    basis = f"{windows} vensters in {estimate.session_count} workouts"
    if estimate.alpha1 is None:
        return (
            f"{label}: niet te schatten ({basis}; nodig zijn {MIN_SESSIONS} workouts en "
            f"{MIN_WINDOWS_EACH_SIDE} vensters aan elke kant, nu {estimate.below_count} eronder "
            f"en {estimate.above_count} erboven)."
        )
    if value is None:
        return (
            f"{label}: α1 {dutch_decimal(estimate.alpha1, 2)} uit {basis} valt buiten wat het "
            "formulier toestaat of ligt niet onder de aerobe grens; niet ingevuld."
        )
    line = f"{label}: α1 {dutch_decimal(value, 2)} uit {basis}"
    if estimate.spread:
        low, high = (dutch_decimal(level, 2) for level in estimate.spread)
        line += f"; de middelste helft van de vensters bij de drempel ligt tussen {low} en {high}"
    return line + "."


def suggest_alpha1_levels(
    session: Session, account_id: int, valid_from: date, zone: ZoneInfo
) -> Alpha1Suggestion:
    """Estimate both levels from the spinning and cycling workouts within a year of the
    profile's start date."""
    middle = datetime.combine(valid_from, time.min, tzinfo=zone)
    period = (middle - HALF_PERIOD, middle + HALF_PERIOD)
    rows = windows_with_thresholds(session, account_id, *period, ESTIMATE_SPORTS)
    estimates = estimates_for(rows)
    values = usable_values(estimates)
    lines = [estimate_line(label, estimates[name], values.get(name)) for name, label in LEVELS]
    return Alpha1Suggestion(values, lines)


def form_with_suggestion(
    form: dict[str, str], valid_from: date, suggestion: Alpha1Suggestion
) -> FormResult:
    """The profile form as it was typed, with the suggested levels filled in and explained."""
    values: dict = {name: form.get(name, "") for name in ("sex", "birth_year", *PROFILE_NUMBERS)}
    values.update(valid_from=valid_from, **suggestion.values)
    return FormResult(values=values, notes=suggestion.lines)
