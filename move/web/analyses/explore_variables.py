"""The variables of the Verkennen tab: label, unit, conversion from SI and how to combine them.

Every key is a value of ExploreWorkout.values. `scale` converts SI to the unit the UI shows
(seconds to hours, m/s to km/h); `method` says how values combine per week, month or year.
"""

from dataclasses import dataclass

from move.analysis.aggregation import MAXIMUM, MEAN, SUM, TIME_WEIGHTED_MEAN

S_PER_HOUR = 3600.0
M_PER_KM = 1000.0
MS_TO_KMH = 3.6
FRACTION_TO_PERCENT = 100.0


@dataclass(frozen=True)
class Variable:
    """A number of a workout that a chart axis can show."""

    key: str
    label: str
    unit: str
    method: str
    scale: float = 1.0
    decimals: int = 0

    @property
    def axis_title(self) -> str:
        """'Afstand (km)', or only the label without a unit."""
        return f"{self.label} ({self.unit})" if self.unit else self.label

    def shown(self, si_value: float | None) -> float | None:
        """The value in the UI unit, or None."""
        return None if si_value is None else si_value * self.scale


VARIABLES = (
    Variable("duration_s", "Duur", "u", SUM, 1 / S_PER_HOUR, 2),
    Variable("distance_m", "Afstand", "km", SUM, 1 / M_PER_KM, 2),
    Variable("ascent_m", "Stijging", "m", SUM),
    Variable("descent_m", "Daling", "m", SUM),
    Variable("avg_speed_ms", "Gemiddelde snelheid", "km/u", TIME_WEIGHTED_MEAN, MS_TO_KMH, 1),
    Variable("max_speed_ms", "Hoogste snelheid", "km/u", MAXIMUM, MS_TO_KMH, 1),
    Variable(
        "flat_speed_ms", "Hellingsgecorrigeerde snelheid", "km/u", TIME_WEIGHTED_MEAN, MS_TO_KMH, 1
    ),
    Variable("avg_hr", "Gemiddelde hartslag", "bpm", TIME_WEIGHTED_MEAN),
    Variable("max_hr", "Hoogste hartslag", "bpm", MAXIMUM),
    Variable("hr_coverage", "Hartslagdekking", "%", MEAN, FRACTION_TO_PERCENT),
    Variable("avg_cadence", "Gemiddelde cadans", "/min", TIME_WEIGHTED_MEAN),
    Variable("avg_power_w", "Gemiddeld vermogen", "W", TIME_WEIGHTED_MEAN),
    Variable("estimated_power_w", "Geschat vermogen", "W", TIME_WEIGHTED_MEAN),
    Variable("best_power_5min_w", "Beste 5 min vermogen", "W", MAXIMUM),
    Variable("best_power_20min_w", "Beste 20 min vermogen", "W", MAXIMUM),
    Variable("best_power_60min_w", "Beste 60 min vermogen", "W", MAXIMUM),
    Variable("trimp", "TRIMP", "", SUM),
    Variable("suunto_tss", "Suunto TSS", "", SUM),
    Variable("suunto_pte", "Suunto PTE", "", MEAN, 1.0, 1),
    Variable("met_minutes", "MET-minuten", "", SUM),
    Variable("moderate_min", "Matig-intensieve minuten", "min", SUM),
    Variable("vigorous_min", "Zwaar-intensieve minuten", "min", SUM),
    Variable("efficiency_factor", "Efficiency factor", "", MEAN, 1.0, 2),
    Variable("decoupling_pct", "Aerobic decoupling", "%", MEAN, 1.0, 1),
    Variable("energy_kcal", "Energie", "kcal", SUM),
    Variable("steps", "Stappen", "", SUM),
    Variable("suunto_recovery_time_s", "Hersteltijd (Suunto)", "u", MEAN, 1 / S_PER_HOUR, 1),
    Variable("vo2max", "VO2max (Suunto)", "ml/kg/min", MEAN, 1.0, 1),
    Variable("hrvt1_bpm", "HRVT1 (DFA-α1)", "bpm", MEAN),
    Variable("alpha1_median", "Mediaan DFA-α1", "", MEAN, 1.0, 2),
    Variable("suunto_aerobic_threshold_bpm", "Aerobe drempel (Suunto)", "bpm", MEAN),
    Variable("suunto_anaerobic_threshold_bpm", "Anaerobe drempel (Suunto)", "bpm", MEAN),
)
VARIABLES_BY_KEY = {variable.key: variable for variable in VARIABLES}


def variable_or_default(key: str | None, default: str) -> Variable:
    """The variable with this key; the default for a missing or unknown key."""
    return VARIABLES_BY_KEY.get(key or "", VARIABLES_BY_KEY[default])
