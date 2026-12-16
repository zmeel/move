"""DFA alpha1 on the workout page: HRVT1, median alpha1, time per alpha1 zone, data quality."""

from move.analysis.dfa_summary import DEFAULT_LEVELS, Alpha1Levels
from move.db.models import WorkoutDfa
from move.web.formatting import duration_text, whole_text
from move.web.workout_metrics_view import decimal_text

PERCENT = 100.0
UNRELIABLE_ARTEFACT_SHARE = 0.03  # above this share alpha1 drifts (Rogers et al. 2021, Sensors)
LEVEL_DECIMALS = 3  # the levels are stored as REAL: 0.9 comes back as 0.8999999761...


def levels_of_row(row: WorkoutDfa) -> Alpha1Levels:
    """The alpha1 levels the row was calculated with, rounded back to what was entered."""
    return Alpha1Levels(
        aerobic=round(row.alpha1_aerobic, LEVEL_DECIMALS),
        anaerobic=round(row.alpha1_anaerobic, LEVEL_DECIMALS),
    )


def level_text(level: float) -> str:
    """An alpha1 level in Dutch notation: 0,75, 0,5, 0,9."""
    return f"{level:g}".replace(".", ",")


def zone_labels(levels: Alpha1Levels) -> tuple[str, str, str]:
    """The three alpha1 zones with the levels that bound them."""
    return (
        f"Onder de aerobe drempel (α1 > {level_text(levels.aerobic)})",
        "Tussen de drempels",
        f"Boven de anaerobe drempel (α1 < {level_text(levels.anaerobic)})",
    )


def hrvt1_label(levels: Alpha1Levels) -> str:
    """'HRVT1 (α1 = 0,75)', with ', persoonlijk' when the profile sets its own levels."""
    personal = ", persoonlijk" if levels != DEFAULT_LEVELS else ""
    return f"HRVT1 (α1 = {level_text(levels.aerobic)}{personal})"


def dfa_figures(row: WorkoutDfa) -> list[tuple[str, str]]:
    """HRVT1 (or why it is missing), median alpha1, windows and the share of artefact beats."""
    hrvt1 = whole_text(row.hrvt1_bpm, "bpm") if row.hrvt1_bpm else "niet te bepalen"
    median = decimal_text(row.alpha1_median, 2) if row.alpha1_median is not None else "–"
    windows = f"{row.window_count} van {row.window_count + row.skipped_count}"
    artefacts = decimal_text(row.artefact_share * PERCENT, 1, "%")
    return [
        (hrvt1_label(levels_of_row(row)), hrvt1),
        ("Mediaan α1", median),
        ("Bruikbare vensters", windows),
        ("Artefacten", artefacts),
    ]


def zone_rows(row: WorkoutDfa) -> list[dict]:
    """Per alpha1 zone: label, time and share of the windows with alpha1."""
    total_s = sum(row.alpha1_zones_s) or 1
    return [
        {"label": label, "time": duration_text(seconds), "share": seconds / total_s}
        for label, seconds in zip(zone_labels(levels_of_row(row)), row.alpha1_zones_s, strict=True)
    ]


def dfa_view(row: WorkoutDfa | None) -> dict | None:
    """What the page shows about DFA alpha1, or None when the workout has no DFA row yet."""
    if row is None:
        return None
    return {
        "figures": dfa_figures(row),
        "zones": zone_rows(row) if row.window_count else [],
        "noisy": row.artefact_share > UNRELIABLE_ARTEFACT_SHARE,
        "has_windows": row.window_count > 0,
        "skipped_text": skipped_text(row),
        "levels": levels_of_row(row),
    }


def skipped_text(row: WorkoutDfa) -> str | None:
    """Why windows got no alpha1: an unstable heart rate, or artefacts and too few beats."""
    if not row.skipped_count:
        return None
    other = row.skipped_count - row.unstable_count
    parts = []
    if row.unstable_count:
        parts.append(f"{row.unstable_count} omdat de hartslag erin meer dan 10 bpm veranderde")
    if other:
        parts.append(f"{other} door artefacten of te weinig slagen")
    windows = "venster kreeg" if row.skipped_count == 1 else "vensters kregen"
    return f"{row.skipped_count} {windows} geen α1: {' en '.join(parts)}."
