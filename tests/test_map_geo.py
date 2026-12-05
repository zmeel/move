"""Heatmap, overlap detection and route lines in PostGIS, on synthetic straight routes."""

import pytest
from sqlalchemy.orm import Session

from move.db.queries.workout_list import WorkoutFilter
from move.geo import route_lines as route_lines_module
from move.geo.bounds import WHOLE_WORLD, BoundingBox
from move.geo.heatmap import heatmap_cells
from move.geo.overlap import map_summary, routes_overlap
from move.geo.route_lines import route_lines
from tests.geo_helpers import (
    CYCLING_ACTIVITY_ID,
    add_route_workout,
    east_line,
    new_account,
    position,
)

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]

ALL = WorkoutFilter()
CLOSEST_ZOOM = 18  # cells of the minimum size, 10 m


def box_around_origin(size_m: float = 2000) -> BoundingBox:
    """The visible area the map would send: a box around the synthetic routes."""
    west, south = position(-size_m, -size_m)
    east, north = position(size_m, size_m)
    return BoundingBox(west, south, east, north)


def test_heatmap_counts_each_workout_once_per_cell(session: Session) -> None:
    """A dense walk (201 points) and a sparse one (2 points) on the same 200 m: 2 per cell."""
    account_id = new_account(session)
    add_route_workout(session, account_id, east_line(200, steps=200), day=1)
    add_route_workout(session, account_id, east_line(200, steps=1), day=2)
    heatmap = heatmap_cells(session, ALL, box_around_origin(), CLOSEST_ZOOM)
    assert heatmap.cell_size_m == 10.0
    # 200 m / 10 m = 20 cell lengths, so 21 cells, give or take one for rounding at the ends
    assert 20 <= len(heatmap.cells) <= 22
    assert {cell.workout_count for cell in heatmap.cells} == {2}
    assert heatmap.max_workouts == 2


def test_heatmap_area_and_filter_select_the_routes(session: Session) -> None:
    account_id = new_account(session)
    add_route_workout(session, account_id, east_line(200), day=1)
    add_route_workout(
        session, account_id, east_line(200, north_m=1000), day=2, activity_id=CYCLING_ACTIVITY_ID
    )
    west, south = position(-50, 900)
    east, north = position(250, 1100)
    around_ride = heatmap_cells(session, ALL, BoundingBox(west, south, east, north), CLOSEST_ZOOM)
    assert around_ride.cells and all(
        cell.latitude > position(0, 900)[1] for cell in around_ride.cells
    )
    walks = WorkoutFilter(sport_code="walking")
    walks_only = heatmap_cells(session, walks, box_around_origin(), CLOSEST_ZOOM)
    assert all(cell.latitude < position(0, 500)[1] for cell in walks_only.cells)


def test_routes_within_25_m_overlap_and_routes_further_apart_do_not(session: Session) -> None:
    account_id = new_account(session)
    add_route_workout(session, account_id, east_line(500), day=1)
    add_route_workout(session, account_id, east_line(500, north_m=40), day=2)
    assert not routes_overlap(session, ALL)
    add_route_workout(session, account_id, east_line(500, north_m=20), day=3)
    assert routes_overlap(session, ALL)


def test_summary_counts_routes_and_gives_their_bounds(session: Session) -> None:
    account_id = new_account(session)
    add_route_workout(session, account_id, east_line(500), day=1)
    summary = map_summary(session, ALL)
    assert summary.route_count == 1 and not summary.overlapping
    west, south = position(0, 0)
    assert summary.bounds.west == pytest.approx(west) and summary.bounds.south == pytest.approx(
        south
    )
    assert map_summary(session, WorkoutFilter(sport_code="cycling")).bounds is None


def test_route_lines_give_the_newest_routes_first(session: Session, monkeypatch) -> None:
    account_id = new_account(session)
    older = add_route_workout(session, account_id, east_line(500), day=1)
    newer = add_route_workout(session, account_id, east_line(500, north_m=1000), day=2)
    lines = route_lines(session, ALL, WHOLE_WORLD, zoom=14)
    assert [line.workout_id for line in lines.lines] == [newer, older] and not lines.truncated
    assert lines.lines[0].geometry["type"] == "LineString"
    monkeypatch.setattr(route_lines_module, "MAX_ROUTE_LINES", 1)
    assert [line.workout_id for line in route_lines(session, ALL, WHOLE_WORLD, 14).lines] == [newer]
    assert route_lines(session, ALL, WHOLE_WORLD, 14).truncated


@pytest.mark.parametrize(("distance_m", "overlapping"), [(23.0, True), (27.0, False)])
def test_overlap_limit_is_25_m_on_the_ground(session: Session, distance_m, overlapping) -> None:
    # At 45 degrees latitude Web Mercator stretches distances by 1 / cos(45) = 1.41; the test
    # must still count metres on the ground.
    account_id = new_account(session)
    add_route_workout(session, account_id, east_line(500), day=1)
    add_route_workout(session, account_id, east_line(500, north_m=distance_m), day=2)
    assert routes_overlap(session, ALL) is overlapping
