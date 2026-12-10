"""Turn one item of the Sports Tracker workout list into the columns of a workout row.

Pure: a dict in, a dict out. Units in the list are already SI (s, m, m/s); times are
milliseconds since 1970 (docs/api-notes.md). A 0 for heart rate, cadence or power means
"not measured" and becomes None.
"""

import hashlib
import json
import re
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

MS_PER_S = 1000
PTE_KEY = "pte"  # Peak Training Effect, in the summary extension of the list item
PTE_MAX = 5.0  # Firstbeat scale: 1.0 (minor) to 5.0 (overreaching)
SMALLINT_MAX = 32_767  # largest value of a PostgreSQL SMALLINT column
WORKOUT_KEY_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,64}")
# Social counters change without the workout changing; they must not trigger a re-import.
VOLATILE_FIELDS = frozenset(
    {"commentCount", "pictureCount", "rankings", "reactionCount", "viewCount"}
)


class InvalidListItemError(ValueError):
    """A list item lacks a usable workoutKey, activityId or startTime."""


def list_item_hash(item: dict[str, Any]) -> str:
    """SHA-256 of the item without its social counters; a new hash means a changed workout."""
    stable_fields = {key: value for key, value in item.items() if key not in VOLATILE_FIELDS}
    canonical = json.dumps(stable_fields, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def positive_or_none(value: Any) -> float | None:
    """Return the value as a float when it is a positive number, else None."""
    if isinstance(value, int | float) and not isinstance(value, bool) and value > 0:
        return float(value)
    return None


def whole_positive_or_none(value: Any) -> int | None:
    """Return the value rounded to a whole number when it is positive, else None."""
    number = positive_or_none(value)
    return None if number is None else round(number)


def small_whole_or_none(value: Any) -> int | None:
    """A positive whole number that fits a SMALLINT column (at most 32767), else None."""
    number = whole_positive_or_none(value)
    return number if number is not None and number <= SMALLINT_MAX else None


def validated_workout_key(item: dict[str, Any]) -> str:
    """Return the workoutKey; it becomes part of a file name, so only safe characters pass."""
    workout_key = item.get("workoutKey")
    if not isinstance(workout_key, str) or not WORKOUT_KEY_PATTERN.fullmatch(workout_key):
        raise InvalidListItemError("The workout has no valid workoutKey")
    return workout_key


def identity_columns(item: dict[str, Any]) -> dict[str, Any]:
    """Key, sport and start time of the workout."""
    activity_id, start_ms = item.get("activityId"), item.get("startTime")
    if not isinstance(activity_id, int) or not isinstance(start_ms, int | float):
        raise InvalidListItemError("The workout has no valid activityId or startTime")
    return {
        "workout_key": validated_workout_key(item),
        "activity_id": activity_id,
        "start_time": datetime.fromtimestamp(start_ms / MS_PER_S, tz=UTC),
        "utc_offset_min": item.get("timeOffsetInMinutes"),
    }


def measurement_columns(item: dict[str, Any]) -> dict[str, Any]:
    """Totals and averages as Sports Tracker calculated them."""
    heart_rate = item.get("hrdata") or {}
    return {
        "duration_s": float(item.get("totalTime") or 0.0),
        "distance_m": positive_or_none(item.get("totalDistance")),
        "ascent_m": item.get("totalAscent"),
        "descent_m": item.get("totalDescent"),
        "avg_hr": small_whole_or_none(heart_rate.get("workoutAvgHR") or heart_rate.get("avg")),
        "max_hr": small_whole_or_none(heart_rate.get("workoutMaxHR") or heart_rate.get("max")),
        "avg_speed_ms": positive_or_none(item.get("avgSpeed")),
        "max_speed_ms": positive_or_none(item.get("maxSpeed")),
        "avg_cadence": small_whole_or_none((item.get("cadence") or {}).get("avg")),
        "avg_power_w": small_whole_or_none(item.get("avgPower")),
        "energy_kcal": whole_positive_or_none(item.get("energyConsumption")),
        "steps": whole_positive_or_none(item.get("stepCount")),
    }


def vo2max_of(item: dict[str, Any]) -> float | None:
    """VO2max from the fitness extension: the measured value, else Suunto's estimate."""
    for extension in item.get("extensions") or []:
        for name in ("vo2Max", "estimatedVo2Max"):
            value = positive_or_none(extension.get(name))
            if value is not None:
                return value
    return None


def values_of_key(data: Any, key: str) -> Iterator[Any]:
    """Every value stored under `key`, at any depth of nested dicts and lists, depth first."""
    if isinstance(data, dict):
        for name, value in data.items():
            if name == key:
                yield value
            yield from values_of_key(value, key)
    elif isinstance(data, list):
        for value in data:
            yield from values_of_key(value, key)


def pte_of(item: dict[str, Any]) -> float | None:
    """Suunto's Peak Training Effect (Firstbeat, 1.0-5.0): the first valid value in the item."""
    for value in values_of_key(item, PTE_KEY):
        pte = positive_or_none(value)
        if pte is not None and pte <= PTE_MAX:
            return pte
    return None


def suunto_columns(item: dict[str, Any]) -> dict[str, Any]:
    """Values that Suunto derived: training stress and effect, recovery time and VO2max."""
    return {
        "suunto_tss": positive_or_none((item.get("tss") or {}).get("trainingStressScore")),
        "suunto_pte": pte_of(item),
        "suunto_recovery_time_s": item.get("recoveryTime"),
        "vo2max": vo2max_of(item),
        "is_manually_added": bool(item.get("isManuallyAdded")),
    }


def summary_columns(item: dict[str, Any]) -> dict[str, Any]:
    """All workout columns that the list item provides, plus the raw item and its hash."""
    return {
        **identity_columns(item),
        **measurement_columns(item),
        **suunto_columns(item),
        "raw_summary": item,
        "list_item_hash": list_item_hash(item),
    }
