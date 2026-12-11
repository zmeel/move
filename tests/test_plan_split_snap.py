"""The map's snap to a waypoint uses the same limits as the server's split."""

import re
from pathlib import Path

from move.planning.day_edits import MAX_CLICK_DISTANCE_M, MIN_PART_M

SNAP_SCRIPT = Path(__file__).parent.parent / "move/web/static/js/plan_split_waypoints.js"


def javascript_constant(name: str) -> float:
    """The number a `const NAME = …;` line in the snap script gives."""
    match = re.search(rf"^const {name} = ([\d.]+);", SNAP_SCRIPT.read_text(), re.MULTILINE)
    assert match, f"{name} not found"
    return float(match.group(1))


def test_snap_limits_match_the_server() -> None:
    assert javascript_constant("SNAP_ROUTE_MAX_M") == MAX_CLICK_DISTANCE_M
    assert javascript_constant("SNAP_END_MIN_M") == MIN_PART_M
