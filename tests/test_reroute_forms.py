"""How the route editor asks for new legs: a profile, or a straight line."""

import pytest

from move.config import get_settings
from move.planning.route_pieces import LegStyle
from move.web.plan_reroute_forms import parse_style

pytestmark = pytest.mark.usefixtures("configured")


def test_a_straight_line_comes_as_the_choice_or_as_a_flag() -> None:
    default = get_settings().brouter_profile
    assert parse_style({}) == LegStyle(False, default)
    assert parse_style({"profile": "mtb"}) == LegStyle(False, "mtb")
    assert parse_style({"profile": "straight"}) == LegStyle(True, default)
    assert parse_style({"profile": "mtb", "straight": "1"}) == LegStyle(True, "mtb")
    assert parse_style({"profile": "unknown"}) is None
