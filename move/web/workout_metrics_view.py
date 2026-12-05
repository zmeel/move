"""Move's own derived values on the workout page: source, load, guideline minutes, performance."""

from move.analysis.intensity_source import HEART_RATE
from move.db.models import WorkoutMetrics
from move.web.analyses.counts import SOURCE_LABELS
from move.web.formatting import speed_kmh_text, whole_text

POWER_LABELS = (
    ("best_power_5min_w", "Beste 5 min"),
    ("best_power_20min_w", "Beste 20 min"),
    ("best_power_60min_w", "Beste 60 min"),
)


def decimal_text(value: float, digits: int, unit: str = "") -> str:
    """A number with a decimal comma, e.g. '1,23' or '4,5 %'."""
    text = f"{value:.{digits}f}".replace(".", ",")
    return f"{text} {unit}".strip()


def load_figures(metrics: WorkoutMetrics) -> list[tuple[str, str]]:
    """TRIMP, MET-minutes and the guideline minutes."""
    figures = [
        ("TRIMP", whole_text(metrics.trimp)),
        ("MET-minuten", whole_text(metrics.met_minutes)),
        ("Matig-intensief", whole_text(metrics.moderate_min, "min")),
        ("Zwaar-intensief", whole_text(metrics.vigorous_min, "min")),
    ]
    return [(label, text) for label, text in figures if text != "–"]


def performance_figures(metrics: WorkoutMetrics) -> list[tuple[str, str]]:
    """Grade-corrected speed, modelled power, efficiency, decoupling and best powers."""
    figures = []
    if metrics.flat_speed_ms:
        figures.append(("Hellingsgecorrigeerde snelheid", speed_kmh_text(metrics.flat_speed_ms)))
    if metrics.estimated_power_w:
        figures.append(("Geschat vermogen", whole_text(metrics.estimated_power_w, "W")))
    if metrics.efficiency_factor:
        figures.append(("Efficiency factor", decimal_text(metrics.efficiency_factor, 2)))
    if metrics.decoupling_pct is not None:
        figures.append(("Aerobic decoupling", decimal_text(metrics.decoupling_pct, 1, "%")))
    for column, label in POWER_LABELS:
        if getattr(metrics, column):
            figures.append((label, whole_text(getattr(metrics, column), "W")))
    return figures


def metrics_view(metrics: WorkoutMetrics | None) -> dict | None:
    """What the page shows about Move's metrics, or None before the worker calculated them."""
    if metrics is None:
        return None
    return {
        "source_label": SOURCE_LABELS.get(metrics.intensity_source, metrics.intensity_source),
        "is_estimate": metrics.intensity_source != HEART_RATE,
        "figures": load_figures(metrics) + performance_figures(metrics),
    }
