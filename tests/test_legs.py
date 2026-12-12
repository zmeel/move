"""The legs of a route as fractions: kept without gaps, moved along with a change."""

import pytest

from move.planning.legs import (
    RouteLeg,
    anchor_fractions,
    closed_legs,
    followed_legs,
    imported_legs,
    is_movable,
    kept_legs,
    leg_section,
    legs_from_json,
    legs_json,
    mirrored_legs,
)
from move.planning.reroute_surface import Section
from move.planning.route_pieces import Piece, piece_legs
from move.routing.brouter import BrouterRoute

ROUTED = [RouteLeg(0.0, 0.5, "routed", "trekking"), RouteLeg(0.5, 1.0, "straight")]


def test_fixed_legs_in_a_row_are_one_and_gaps_close() -> None:
    legs = [
        RouteLeg(0.0, 0.3, "fixed"),
        RouteLeg(0.3, 0.6, "fixed"),
        RouteLeg(0.7, 0.9, "straight"),
    ]
    assert closed_legs(legs) == [RouteLeg(0.0, 0.6, "fixed"), RouteLeg(0.6, 1.0, "straight")]
    assert closed_legs([]) == imported_legs()


def test_legs_round_trip_through_json_and_none_is_one_fixed_leg() -> None:
    assert legs_from_json(legs_json(ROUTED)) == ROUTED
    assert legs_from_json(None) == [RouteLeg(0.0, 1.0, "fixed")]


def test_a_new_part_in_the_middle_of_a_fixed_route_cuts_it() -> None:
    # The route was 10 long; 4..6 became a part of 4, so the route is 12 long.
    part = [RouteLeg(0.0, 0.5, "routed", "gravel"), RouteLeg(0.5, 1.0, "routed", "gravel")]
    legs = followed_legs(imported_legs(), Section(0.4, 0.6), (10.0, 12.0), part)
    assert [(round(leg.start_fraction, 4), leg.kind) for leg in legs] == [
        (0.0, "fixed"), (0.3333, "routed"), (0.5, "routed"), (0.6667, "fixed")
    ]  # fmt: skip
    assert anchor_fractions(legs)[-1] == 1.0


def test_only_support_points_between_legs_that_are_not_fixed_move() -> None:
    legs = [RouteLeg(0.0, 0.4, "fixed"), *[RouteLeg(0.4 + 0.3 * i, 0.7 + 0.3 * i, "straight")
                                          for i in range(2)]]  # fmt: skip
    assert [is_movable(legs, index) for index in range(4)] == [False, False, True, True]
    assert leg_section(legs, 2) == Section(0.4, 1.0)
    assert leg_section(legs, 3) == Section(pytest.approx(0.7), 1.0)


def test_turning_around_and_cutting_keep_the_legs() -> None:
    assert mirrored_legs(ROUTED) == [RouteLeg(0.0, 0.5, "straight"),
                                     RouteLeg(0.5, 1.0, "routed", "trekking")]  # fmt: skip
    assert kept_legs(ROUTED, Section(0.25, 1.0)) == [
        RouteLeg(0.0, pytest.approx(1 / 3), "routed", "trekking"),
        RouteLeg(pytest.approx(1 / 3), 1.0, "straight"),
    ]


def test_each_piece_becomes_a_leg_by_its_flat_length() -> None:
    short = BrouterRoute([(0.0, 0.0, 0.0), (1.0, 0.0, 0.0)], 1.0)
    long = BrouterRoute([(1.0, 0.0, 0.0), (4.0, 0.0, 0.0)], 3.0)
    legs = piece_legs([Piece(short, "straight"), Piece(long, "routed", "mtb")])
    assert legs == [RouteLeg(0.0, 0.25, "straight"), RouteLeg(0.25, 1.0, "routed", "mtb")]
