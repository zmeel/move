"""Which intensity measure a workout uses (SPEC 8.0). The rule follows the data, not the sport."""

from move.analysis.heart_rate_zones import MIN_HEART_RATE_COVERAGE

HEART_RATE = "heart_rate"
SPEED_MODEL = "speed_model"
MET_TABLE = "met_table"
# The speed model has an equation for these sports only (SPEC 8.0.1).
SPEED_MODEL_SPORTS = ("walking", "cycling")
MIN_SPEED_COVERAGE = 0.8  # same bar as for heart rate


def choose_intensity_source(sport_code: str, hr_coverage: float, speed_coverage: float) -> str:
    """heart_rate at >= 80 % heart rate; else speed_model (walking, cycling); else met_table."""
    if hr_coverage >= MIN_HEART_RATE_COVERAGE:
        return HEART_RATE
    if sport_code in SPEED_MODEL_SPORTS and speed_coverage >= MIN_SPEED_COVERAGE:
        return SPEED_MODEL
    return MET_TABLE
