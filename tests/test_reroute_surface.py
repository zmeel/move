"""The surface of a day after a stretch of its route was replaced or the route turned around:
worked out by hand."""

import pytest

from move.planning.reroute_surface import Section, mirrored_stretches, rerouted_stretches
from move.planning.surfaces import SurfaceStretch

GRAVEL = SurfaceStretch(0.0, 0.5, "gravel", "gravel")
ASPHALT = SurfaceStretch(0.5, 1.0, "paved", "asphalt")


def rounded(stretches: list[SurfaceStretch]) -> list[tuple]:
    """Start, end and surface of each stretch, to four decimals."""
    return [(round(s.start_fraction, 4), round(s.end_fraction, 4), s.surface) for s in stretches]


def test_the_parts_around_a_longer_new_stretch_keep_their_surface() -> None:
    # A route of 10 km; 4 to 6 km becomes a detour of 7 km: 15 km in all.
    # Before: 0-4 km is 0 to 4/15; after: 6-10 km is 11/15 to 1.
    result = rerouted_stretches([GRAVEL, ASPHALT], Section(0.4, 0.6), Section(4 / 15, 11 / 15))
    assert rounded(result) == [
        (0.0, 0.2667, "gravel"),
        (0.2667, 0.7333, "unknown"),
        (0.7333, 1.0, "paved"),
    ]
    assert result[-1].osm_surface == "asphalt"


def test_a_stretch_at_the_start_leaves_nothing_before_it() -> None:
    result = rerouted_stretches([GRAVEL, ASPHALT], Section(0.0, 0.25), Section(0.0, 0.5))
    assert rounded(result) == [(0.0, 0.5, "unknown"), (0.5, 0.6667, "gravel"),
                               (0.6667, 1.0, "paved")]  # fmt: skip
    assert result[1].end_fraction == pytest.approx(2 / 3)


def test_a_route_turned_around_keeps_its_surface_mirrored() -> None:
    # Gravel 0-0.3, asphalt 0.3-1: the other way round, asphalt 0-0.7 and gravel 0.7-1.
    gravel = SurfaceStretch(0.0, 0.3, "gravel", "gravel")
    result = mirrored_stretches([gravel, SurfaceStretch(0.3, 1.0, "paved", "asphalt")])
    assert rounded(result) == [(0.0, 0.7, "paved"), (0.7, 1.0, "gravel")]
    assert result[0].osm_surface == "asphalt"
