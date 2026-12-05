"""Personal records per sport (SPEC section 8.6). Estimated power never counts for records."""

from collections.abc import Iterable
from dataclasses import dataclass, field

# Average speed only counts from a minimum distance, so a 200 m stroll is not a record.
MIN_DISTANCE_FOR_SPEED_M = {"walking": 1_000.0, "cycling": 5_000.0}
DEFAULT_MIN_DISTANCE_FOR_SPEED_M = 1_000.0
POWER_WINDOWS_S = (5 * 60, 20 * 60, 60 * 60)


@dataclass(frozen=True)
class RecordCandidate:
    """What a workout could set a record with; best_power_w holds measured power only."""

    workout_id: int
    sport_code: str
    distance_m: float | None
    duration_s: float
    ascent_m: float | None
    avg_speed_ms: float | None
    best_power_w: dict[int, float] = field(default_factory=dict)


@dataclass(frozen=True)
class Record:
    """The best value of one kind, and the workout that set it."""

    kind: str
    value: float
    workout_id: int


def speed_counts(candidate: RecordCandidate) -> float | None:
    """The average speed if the workout is long enough for a speed record."""
    minimum_m = MIN_DISTANCE_FOR_SPEED_M.get(candidate.sport_code, DEFAULT_MIN_DISTANCE_FOR_SPEED_M)
    return candidate.avg_speed_ms if (candidate.distance_m or 0) >= minimum_m else None


def record_values(candidate: RecordCandidate) -> dict[str, float | None]:
    """Every record kind with the workout's value for it."""
    values = {
        "distance_m": candidate.distance_m,
        "duration_s": candidate.duration_s,
        "ascent_m": candidate.ascent_m,
        "avg_speed_ms": speed_counts(candidate),
    }
    for window_s in POWER_WINDOWS_S:
        values[f"power_{window_s // 60}min_w"] = candidate.best_power_w.get(window_s)
    return values


def records_per_sport(candidates: Iterable[RecordCandidate]) -> dict[str, dict[str, Record]]:
    """Per sport and kind the highest value; pass candidates oldest first (earliest wins ties)."""
    records: dict[str, dict[str, Record]] = {}
    for candidate in candidates:
        sport = records.setdefault(candidate.sport_code, {})
        for kind, value in record_values(candidate).items():
            if value is not None and value > 0 and (kind not in sport or value > sport[kind].value):
                sport[kind] = Record(kind, value, candidate.workout_id)
    return records
