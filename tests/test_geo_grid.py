"""Grid sizes per zoom level and reading the visible area, with hand-calculated values."""

import pytest

from move.geo.bounds import MAX_MERCATOR_LATITUDE, WHOLE_WORLD, BoundingBox, parse_bounding_box
from move.geo.grid import (
    clamp_zoom,
    ground_pixel_size_m,
    heat_cell_size_m,
    mercator_grid_size,
    mercator_pixel_size,
)


def test_pixel_size_halves_with_every_zoom_level() -> None:
    assert mercator_pixel_size(0) == pytest.approx(156_543.034)
    assert mercator_pixel_size(18) == pytest.approx(156_543.034 / 262_144)  # 0.597 m


def test_ground_pixel_size_shrinks_with_latitude() -> None:
    # 156 543.034 * cos(60 degrees) / 2**10 = 156 543.034 * 0.5 / 1024 = 76.437 m
    assert ground_pixel_size_m(10, 60) == pytest.approx(76.437, abs=0.001)


def test_heat_cell_is_ten_pixels_but_at_least_ten_metres() -> None:
    assert heat_cell_size_m(10, 60) == pytest.approx(10 * 76.437, abs=0.01)  # 764.4 m
    # zoom 18 at 52 degrees: 10 * 0.597 * 0.616 = 3.7 m, so the 10 m minimum applies
    assert heat_cell_size_m(18, 52) == 10.0


def test_mercator_grid_is_stretched_by_one_over_cos_latitude() -> None:
    assert mercator_grid_size(10, 60) == pytest.approx(20.0)  # 10 / cos(60) = 10 / 0.5
    assert mercator_grid_size(10, 0) == pytest.approx(10.0)


def test_zoom_stays_within_the_tile_levels() -> None:
    assert (clamp_zoom(-1), clamp_zoom(12), clamp_zoom(25)) == (0, 12, 18)


def test_bounding_box_is_read_from_west_south_east_north() -> None:
    assert parse_bounding_box("4.8,52.3,5.0,52.4") == BoundingBox(4.8, 52.3, 5.0, 52.4)
    assert parse_bounding_box("4.8,52.3,5.0,52.4").center_latitude == pytest.approx(52.35)


@pytest.mark.parametrize("text", [None, "", "abc", "1,2,3", "5,52,4,53", "1,53,2,52", "nan,1,2,3"])
def test_unusable_bounding_box_means_the_whole_world(text: str | None) -> None:
    assert parse_bounding_box(text) == WHOLE_WORLD


def test_bounding_box_is_clamped_to_web_mercator() -> None:
    box = parse_bounding_box("-200,-90,200,90")
    assert (box.west, box.east) == (-180.0, 180.0)
    assert (box.south, box.north) == (-MAX_MERCATOR_LATITUDE, MAX_MERCATOR_LATITUDE)
