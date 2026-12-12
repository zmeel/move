"""The surface of a new part of a route from BRouter's roads: worked out by hand."""

from move.planning.route_surface import part_shares, part_stretches
from move.routing.brouter_ways import WayPart

# A line of 0.04 degree (flat): 0.01 east, 0.01 north, 0.02 east.
LINE = [(4.0, 50.0, 0.0), (4.01, 50.0, 0.0), (4.01, 50.01, 0.0), (4.03, 50.01, 0.0)]
TRACK = {"highway": "track", "surface": "gravel"}
STREET = {"highway": "residential"}  # no surface tag: a street counts as paved


def rounded(stretches: list) -> list[tuple]:
    """Start and end (to six decimals), surface and surface tag of each stretch."""
    return [(round(s.start_fraction, 6), round(s.end_fraction, 6), s.surface, s.osm_surface)
            for s in stretches]  # fmt: skip


def test_blocks_of_road_become_stretches_by_their_end_points() -> None:
    # Gravel to the second point and on to the third (0.02 of 0.04): one stretch to 0.5.
    parts = [WayPart(4010000, 50000000, 716, TRACK), WayPart(4010000, 50010000, 1112, TRACK),
             WayPart(4030000, 50010000, 1430, STREET)]  # fmt: skip
    stretches = part_stretches(LINE, parts)
    assert rounded(stretches) == [(0.0, 0.5, "gravel", "gravel"), (0.5, 1.0, "paved", None)]


def test_a_block_whose_end_is_not_on_the_line_adds_nothing() -> None:
    parts = [WayPart(4010000, 50000000, 716, TRACK), WayPart(4020000, 50020000, 10, STREET),
             WayPart(4030000, 50010000, 2542, STREET)]  # fmt: skip
    stretches = part_stretches(LINE, parts)
    assert rounded(stretches) == [(0.0, 0.25, "gravel", "gravel"), (0.25, 1.0, "paved", None)]
    assert part_stretches(LINE, []) == []


def test_the_shares_go_by_brouters_metres() -> None:
    # Gravel 716 + 1112 = 1828 m of 3258 m: 56 %; paved 1430 m: 44 %.
    parts = [WayPart(4010000, 50000000, 716, TRACK), WayPart(4010000, 50010000, 1112, TRACK),
             WayPart(4030000, 50010000, 1430, STREET)]  # fmt: skip
    assert part_shares(parts) == [("Asfalt / verhard", 44), ("Gravel", 56)]
