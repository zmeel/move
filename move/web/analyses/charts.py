"""Chart specifications for the browser: plain dicts that static/js/charts.js turns into Chart.js.

Values are in the units the UI shows (hours, km, km/h), already converted from SI.
"""

from datetime import date

SPORT_COLORS = {
    "walking": "#2e7d32",
    "cycling": "#1565c0",
    "indoor_cycling": "#c62828",
    "weight_training": "#6a1b9a",
    "pilates": "#ef6c00",
    "other": "#757575",
}
ZONE_COLORS = ("#b0bec5", "#90caf9", "#81c784", "#ffd54f", "#ffb74d", "#e57373")
REFERENCE_COLOR = "#455a64"
MONTH_NAMES = ("jan", "feb", "mrt", "apr", "mei", "jun", "jul", "aug", "sep", "okt", "nov", "dec")


def day_label(day: date) -> str:
    """'3 jun 2024'."""
    return f"{day.day} {MONTH_NAMES[day.month - 1]} {day.year}"


def month_label(day: date) -> str:
    """'jun 2024'."""
    return f"{MONTH_NAMES[day.month - 1]} {day.year}"


def period_label(day: date, period: str) -> str:
    """Label of a week (its Monday), month or year."""
    if period == "year":
        return str(day.year)
    return month_label(day) if period == "month" else day_label(day)


def dataset(label: str, data: list, color: str, kind: str | None = None, **extra) -> dict:
    """One series; `kind` overrides the chart type (a line on a bar chart)."""
    series = {"label": label, "data": data, "color": color, **extra}
    if kind:
        series["type"] = kind
    return series


def reference_line(label: str, value: float, count: int) -> dict:
    """A dashed horizontal line, such as the 150-minute guideline."""
    return dataset(label, [value] * count, REFERENCE_COLOR, "line", dashed=True, stack="reference")


def chart(kind: str, title: str, labels: list | None, datasets: list[dict], **options) -> dict:
    """A chart: kind is bar, line or scatter; options are y_title, x_title and stacked."""
    return {"kind": kind, "title": title, "labels": labels, "datasets": datasets, **options}
