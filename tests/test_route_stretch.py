"""The stretch of an inspiration route between two taps, and estimated elevations (pure)."""

import pytest

from move.planning.day_edits import DayEditError
from move.planning.route_heights import with_heights
from move.planning.route_stretch import stretch_between

# Two stages east along the equator (0.01 degree is 1112 m), with a gap from 0.03 to 0.05.
STAGES = [
    [(0.0, 0.0, 10.0), (0.01, 0.0, 20.0), (0.02, 0.0, 30.0), (0.03, 0.0, 40.0)],
    [(0.05, 0.0, 100.0), (0.06, 0.0, 110.0)],
]
# Out over 0.02 degree and back over the same road, then north.
OUT_AND_BACK = [[(0.0, 0.0, 0.0), (0.02, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.02, 0.0)]]
HUNDREDTH_M = 1111.95  # 6371 km x pi / 180 / 100


def rounded(lines: list) -> list:
    """The lines with coordinates to 6 decimals and elevations to 0.1 m."""
    return [[(round(x, 6), round(y, 6), round(z, 1)) for x, y, z in line] for line in lines]


def test_a_stretch_starts_and_ends_at_the_taps() -> None:
    stretch = stretch_between(STAGES, (0.0001, 0.005), (0.0, 0.025))  # first tap 11 m aside
    assert rounded(stretch.lines) == [
        [(0.005, 0.0, 15.0), (0.01, 0.0, 20.0), (0.02, 0.0, 30.0), (0.025, 0.0, 35.0)]
    ]
    assert stretch.length_m == pytest.approx(2 * HUNDREDTH_M, rel=1e-4)


def test_taps_in_the_other_order_give_the_stretch_the_other_way() -> None:
    stretch = stretch_between(STAGES, (0.0, 0.055), (0.0, 0.025))
    assert rounded(stretch.lines) == [
        [(0.055, 0.0, 105.0), (0.05, 0.0, 100.0)],
        [(0.03, 0.0, 40.0), (0.025, 0.0, 35.0)],
    ]
    assert stretch.length_m == pytest.approx(HUNDREDTH_M, rel=1e-4)  # without the gap


def test_a_tap_at_the_end_of_a_stage_adds_no_loose_point() -> None:
    stretch = stretch_between(STAGES, (0.0, 0.03), (0.0, 0.06))
    assert rounded(stretch.lines) == [[(0.05, 0.0, 100.0), (0.06, 0.0, 110.0)]]


def test_a_place_passed_twice_gives_the_shortest_stretch() -> None:
    stretch = stretch_between(OUT_AND_BACK, (0.0, 0.01), (0.01, 0.0))
    # From the way back: 0.01 degree to the crossing and 0.01 north; not first 0.03 further.
    assert stretch.length_m == pytest.approx(2 * HUNDREDTH_M, rel=1e-4)
    assert rounded(stretch.lines) == [[(0.01, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.01, 0.0)]]


def test_taps_beside_the_route_or_too_close_together_are_refused() -> None:
    with pytest.raises(DayEditError, match="gele band"):
        stretch_between(STAGES, (0.001, 0.005), (0.0, 0.025))  # 111 m aside
    with pytest.raises(DayEditError, match="50 m"):
        stretch_between(STAGES, (0.0, 0.005), (0.0, 0.0053))


def test_unknown_heights_lie_between_the_known_ones() -> None:
    points = [(0.0, 0.0, 10.0), (0.01, 0.0, None), (0.04, 0.0, 50.0), (0.05, 0.0, None)]
    # A quarter of the way from 10 to 50 m is 20 m; after the last known one it stays level.
    assert [point[2] for point in with_heights(points)] == pytest.approx([10.0, 20.0, 50.0, 50.0])


def test_heights_start_level_and_are_zero_without_any() -> None:
    assert [z for _, _, z in with_heights([(0.0, 0.0, None), (0.01, 0.0, 5.0)])] == [5.0, 5.0]
    assert [z for _, _, z in with_heights([(0.0, 0.0, None), (0.01, 0.0, None)])] == [0.0, 0.0]
