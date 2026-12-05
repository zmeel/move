"""Mapping of workout list items to workout columns (synthetic list fixture)."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from move.importer.summary import InvalidListItemError, list_item_hash, summary_columns

LIST_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "api" / "workout_list.json"


@pytest.fixture
def items() -> list[dict]:
    """The three synthetic list items: walk, indoor cycling, old swim."""
    return json.loads(LIST_FIXTURE.read_text())["payload"]


def test_walk_is_mapped_to_si_columns(items) -> None:
    columns = summary_columns(items[0])
    assert columns["workout_key"] == "synthetic0000000000walk1"
    assert columns["start_time"] == datetime(2024, 5, 1, 8, 0, tzinfo=UTC)
    assert columns["utc_offset_min"] == 120
    assert (columns["duration_s"], columns["distance_m"]) == (60.0, 90.0)
    assert columns["avg_hr"] is None  # 0 means: no heart rate measured
    assert (columns["avg_cadence"], columns["vo2max"]) == (55, 41.5)
    assert columns["suunto_tss"] == 1.2
    assert columns["raw_summary"] is items[0]


def test_indoor_ride_without_distance_uses_the_estimated_vo2max(items) -> None:
    columns = summary_columns(items[1])
    assert columns["distance_m"] is None
    assert columns["avg_speed_ms"] is None
    assert (columns["avg_hr"], columns["max_hr"]) == (122, 128)
    assert columns["vo2max"] == 42.0
    assert columns["suunto_recovery_time_s"] == 3600


def test_hash_ignores_social_counters_but_sees_real_changes(items) -> None:
    original = list_item_hash(items[0])
    assert list_item_hash({**items[0], "viewCount": 99, "commentCount": 2}) == original
    assert list_item_hash({**items[0], "activityId": 2}) != original
    assert len(original) == 64


@pytest.mark.parametrize(
    "change",
    [
        {"workoutKey": "../../etc/passwd"},
        {"workoutKey": None},
        {"activityId": "0"},
        {"startTime": None},
    ],
)
def test_items_without_valid_identity_are_refused(items, change) -> None:
    with pytest.raises(InvalidListItemError):
        summary_columns({**items[0], **change})
