"""Tests for the pure helper functions of the API exploration script."""

import importlib.util
import sys
from pathlib import Path

SCRIPT_PATH = Path(__file__).resolve().parent.parent / "scripts" / "explore_api.py"


def load_explore_module():
    """Import scripts/explore_api.py as a module without making scripts/ a package."""
    spec = importlib.util.spec_from_file_location("explore_api", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look the module up here
    spec.loader.exec_module(module)
    return module


explore = load_explore_module()

DAY_MS = 86_400_000
WORKOUTS = [
    {
        "activityId": 0,
        "startTime": 0,
        "totalTime": 1800,
        "totalDistance": 2000,
        "hrdata": None,
    },
    {
        "activityId": 0,
        "startTime": 2 * DAY_MS,
        "totalTime": 3600,
        "totalDistance": 4000,
    },
    {"activityId": 2, "startTime": DAY_MS, "totalTime": 2400, "totalDistance": 0},
]


def test_session_key_is_found_at_top_level_or_in_payload() -> None:
    assert explore.find_session_key({"sessionkey": "a"}) == "a"
    assert explore.find_session_key({"payload": {"sessionkey": "b"}}) == "b"
    assert explore.find_session_key({"payload": None}) is None


def test_structure_shows_types_and_reduces_lists() -> None:
    value = {"key": "x", "points": [{"lat": 1.0}, {"lat": 2.0}], "empty": []}
    expected = {"key": "str", "points": [{"lat": "float"}], "empty": []}
    assert explore.describe_structure(value) == expected


def test_field_coverage_ignores_empty_values() -> None:
    coverage = explore.calculate_field_coverage(WORKOUTS)
    assert coverage["totalDistance"] == 1.0
    assert "hrdata" not in coverage


def test_activity_summary() -> None:
    groups = explore.group_by_activity(WORKOUTS)
    summary = explore.summarize_activity(groups[0])
    assert summary["count"] == 2
    assert summary["first"] == "1970-01-01"
    assert summary["last"] == "1970-01-03"
    assert summary["median_duration_min"] == 45.0
    assert summary["median_distance_km"] == 3.0
    assert explore.summarize_activity(groups[2])["share_with_distance"] == 0.0


def test_example_is_most_recent_workout() -> None:
    groups = explore.group_by_activity(WORKOUTS)
    assert explore.pick_example(groups[0])["startTime"] == 2 * DAY_MS
