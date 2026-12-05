"""Tab Records (SPEC 8.6): per sport the best distance, duration, ascent, speed and power."""

from datetime import date

from move.analysis.records import Record, RecordCandidate, records_per_sport
from move.db.queries.analysis_data import AnalysisWorkout
from move.web.analyses.inputs import TabInputs
from move.web.formatting import distance_km_text, duration_text, speed_kmh_text

KIND_LABELS = {
    "distance_m": "Langste afstand",
    "duration_s": "Langste duur",
    "ascent_m": "Meeste hoogtemeters",
    "avg_speed_ms": "Hoogste gemiddelde snelheid",
    "power_5min_w": "Beste vermogen 5 min",
    "power_20min_w": "Beste vermogen 20 min",
    "power_60min_w": "Beste vermogen 60 min",
}


def value_text(kind: str, value: float) -> str:
    """A record value in the units of the UI."""
    if kind == "distance_m":
        return distance_km_text(value)
    if kind == "duration_s":
        return duration_text(value)
    if kind == "avg_speed_ms":
        return speed_kmh_text(value)
    unit = "m" if kind == "ascent_m" else "W"
    return f"{round(value)} {unit}"


def candidate_from(workout: AnalysisWorkout) -> RecordCandidate:
    """What a workout can set a record with (measured power only)."""
    return RecordCandidate(
        workout.id,
        workout.sport_code,
        workout.distance_m,
        workout.duration_s,
        workout.ascent_m,
        workout.avg_speed_ms,
        workout.best_power_w,
    )


def record_row(kind: str, record: Record, days: dict[int, date]) -> dict:
    """A table row: what, how much, and when (with a link to the workout)."""
    return {
        "label": KIND_LABELS[kind],
        "value": value_text(kind, record.value),
        "workout_id": record.workout_id,
        "day": days[record.workout_id],
    }


def build(inputs: TabInputs) -> dict:
    """Records per sport in the period, with a link to the workout that set each."""
    workouts = inputs.in_period
    names = {w.sport_code: w.sport_name for w in workouts}
    days = {w.id: w.day for w in workouts}
    sports = [
        {"name": names[sport], "rows": [record_row(k, r, days) for k, r in records.items()]}
        for sport, records in records_per_sport(candidate_from(w) for w in workouts).items()
    ]
    return {"sports": sorted(sports, key=lambda sport: sport["name"])}
