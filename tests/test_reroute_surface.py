"""The surface of a route after a stretch of it was replaced, it was made longer or shorter, or
it was turned around: worked out by hand."""

import pytest

from move.planning.reroute_surface import (
    Section,
    followed_surface,
    kept_stretches,
    mirrored_stretches,
    rerouted_stretches,
    section_shares,
)
from move.planning.surfaces import SurfaceStretch

GRAVEL = SurfaceStretch(0.0, 0.5, "gravel", "gravel")
ASPHALT = SurfaceStretch(0.5, 1.0, "paved", "asphalt")


def rounded(stretches: list[SurfaceStretch]) -> list[tuple]:
    """Start, end and surface of each stretch, to four decimals."""
    return [(round(s.start_fraction, 4), round(s.end_fraction, 4), s.surface) for s in stretches]


def test_the_parts_around_a_longer_new_stretch_keep_their_surface() -> None:
    # A route of 10 km; 4 to 6 km becomes a detour of 7 km: 15 km in all.
    # Before: 0-4 km is 0 to 4/15; after: 6-10 km is 11/15 to 1.
    result = rerouted_stretches([GRAVEL, ASPHALT], Section(0.4, 0.6), Section(4 / 15, 11 / 15), [])
    assert rounded(result) == [
        (0.0, 0.2667, "gravel"),
        (0.2667, 0.7333, "unknown"),
        (0.7333, 1.0, "paved"),
    ]
    assert result[-1].osm_surface == "asphalt"


def test_a_stretch_at_the_start_leaves_nothing_before_it() -> None:
    result = rerouted_stretches([GRAVEL, ASPHALT], Section(0.0, 0.25), Section(0.0, 0.5), [])
    assert rounded(result) == [(0.0, 0.5, "unknown"), (0.5, 0.6667, "gravel"),
                               (0.6667, 1.0, "paved")]  # fmt: skip
    assert result[1].end_fraction == pytest.approx(2 / 3)


def test_a_route_turned_around_keeps_its_surface_mirrored() -> None:
    # Gravel 0-0.3, asphalt 0.3-1: the other way round, asphalt 0-0.7 and gravel 0.7-1.
    gravel = SurfaceStretch(0.0, 0.3, "gravel", "gravel")
    result = mirrored_stretches([gravel, SurfaceStretch(0.3, 1.0, "paved", "asphalt")])
    assert rounded(result) == [(0.0, 0.7, "paved"), (0.7, 1.0, "gravel")]
    assert result[0].osm_surface == "asphalt"


def test_a_new_stretch_with_known_roads_gets_their_surface() -> None:
    # The new part (0.4 to 0.6 of the new route) is gravel for its first quarter, then unpaved.
    part = [
        SurfaceStretch(0.0, 0.25, "gravel", "gravel"),
        SurfaceStretch(0.25, 1.0, "unpaved", None),
    ]
    result = rerouted_stretches([GRAVEL, ASPHALT], Section(0.4, 0.6), Section(0.4, 0.6), part)
    assert rounded(result) == [
        (0.0, 0.4, "gravel"), (0.4, 0.45, "gravel"), (0.45, 0.6, "unpaved"), (0.6, 1.0, "paved")
    ]  # fmt: skip


def test_the_surface_of_a_section_is_shared_by_its_length() -> None:
    # 0.4 to 0.6 of gravel to 0.5, asphalt after: half and half; 0.3 to 0.6: two thirds gravel.
    assert section_shares([GRAVEL, ASPHALT], Section(0.4, 0.6)) == [
        ("Asfalt / verhard", 50), ("Gravel", 50)]  # fmt: skip
    assert section_shares([GRAVEL, ASPHALT], Section(0.3, 0.6)) == [
        ("Asfalt / verhard", 33), ("Gravel", 67)]  # fmt: skip
    assert section_shares([], Section(0.3, 0.6)) == []


def test_followed_surface_scales_the_parts_around_by_the_flat_lengths() -> None:
    # As the first test, with lengths: 10 before and 15 after. The new part has its own roads.
    result = followed_surface([GRAVEL, ASPHALT], Section(0.4, 0.6), (10.0, 15.0), [GRAVEL])
    assert rounded(result) == [
        (0.0, 0.2667, "gravel"), (0.2667, 0.5, "gravel"), (0.7333, 1.0, "paved")]  # fmt: skip


def test_followed_surface_is_unknown_without_a_surface_of_the_route_or_the_part() -> None:
    assert followed_surface(None, Section(0.4, 0.6), (10.0, 15.0), []) is None
    assert followed_surface([GRAVEL, ASPHALT], Section(0.4, 0.6), (10.0, 15.0), None) is None


def test_a_longer_end_grows_from_an_empty_stretch_at_the_end() -> None:
    # 10 km made 12 km at its end: the old route is 0 to 10/12, the new part 10/12 to 1.
    result = followed_surface([GRAVEL, ASPHALT], Section(1.0, 1.0), (10.0, 12.0), [])
    assert rounded(result) == [
        (0.0, 0.4167, "gravel"), (0.4167, 0.8333, "paved"), (0.8333, 1.0, "unknown")]  # fmt: skip


def test_a_shorter_route_keeps_the_surface_of_the_part_kept() -> None:
    # The first 0.8 of the route is kept: gravel 0-0.5 becomes 0-0.625, asphalt the rest.
    kept = kept_stretches([GRAVEL, ASPHALT], Section(0.0, 0.8))
    assert rounded(kept) == [(0.0, 0.625, "gravel"), (0.625, 1.0, "paved")]
    assert rounded(kept_stretches([GRAVEL, ASPHALT], Section(0.6, 1.0))) == [(0.0, 1.0, "paved")]
    assert kept_stretches(None, Section(0.0, 0.8)) is None
