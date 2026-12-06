"""Heatmap, overlap detection and route lines in PostGIS, on synthetic straight routes."""

from math import cos, hypot, radians

import pytest
from sqlalchemy.orm import Session

from move.db.queries.workout_list import WorkoutFilter
from move.geo import route_lines as route_lines_module
from move.geo.bounds import WHOLE_WORLD, BoundingBox
from move.geo.heatmap import HeatSegment, heatmap_segments
from move.geo.overlap import map_summary, routes_overlap
from move.geo.route_lines import route_lines
from tests.geo_helpers import (
    CYCLING_ACTIVITY_ID,
    METRES_PER_DEGREE_LATITUDE,
    ORIGIN_LATITUDE,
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


def test_heatmap_counts_each_workout_once_per_segment(session: Session) -> None:
    """A dense walk (201 points) and a sparse one (2 points) on the same 200 m: 2 per segment."""
    account_id = new_account(session)
    add_route_workout(session, account_id, east_line(200, steps=200), day=1)
    add_route_workout(session, account_id, east_line(200, steps=1), day=2)
    heatmap = heatmap_segments(session, ALL, box_around_origin(), CLOSEST_ZOOM)
    assert heatmap.cell_size_m == 10.0
    # 200 m / 10 m = 20 cell lengths, so 20 steps, give or take one for rounding at the ends
    assert 19 <= len(heatmap.segments) <= 21
    assert {segment.workout_count for segment in heatmap.segments} == {2}
    assert heatmap.max_workouts == 2


def test_a_walk_there_and_back_counts_once(session: Session) -> None:
    there, back = position(0, 0), position(200, 0)
    route = (
        f"SRID=4326;LINESTRING({there[0]} {there[1]}, {back[0]} {back[1]}, {there[0]} {there[1]})"
    )
    add_route_workout(session, new_account(session), route, day=1)
    heatmap = heatmap_segments(session, ALL, box_around_origin(), CLOSEST_ZOOM)
    assert heatmap.segments and heatmap.max_workouts == 1


def test_segments_follow_the_route_instead_of_the_grid(session: Session) -> None:
    """Cells are drawn at the average position of the route in them: the line stays straight."""
    add_route_workout(session, new_account(session), east_line(200, north_m=3), day=1)
    heatmap = heatmap_segments(session, ALL, box_around_origin(), CLOSEST_ZOOM)
    route_latitude = position(0, 3)[1]
    for segment in heatmap.segments:
        assert segment.start_latitude == pytest.approx(route_latitude, abs=1e-7)  # about 1 cm
        assert segment.end_latitude == pytest.approx(route_latitude, abs=1e-7)


def segment_length_m(segment: HeatSegment) -> float:
    """Approximate length on the ground; fine for segments of a few metres near the origin."""
    north_m = (segment.end_latitude - segment.start_latitude) * METRES_PER_DEGREE_LATITUDE
    east_degrees = segment.end_longitude - segment.start_longitude
    east_m = east_degrees * METRES_PER_DEGREE_LATITUDE * cos(radians(ORIGIN_LATITUDE))
    return hypot(north_m, east_m)


def test_parts_of_a_clipped_route_are_not_joined(session: Session) -> None:
    """A route that leaves the area and comes back is two parts; no line jumps between them."""
    out_and_back = [position(0, 0), position(0, 500), position(100, 500), position(100, 0)]
    points = ", ".join(f"{lon} {lat}" for lon, lat in out_and_back)
    add_route_workout(session, new_account(session), f"SRID=4326;LINESTRING({points})", day=1)
    west, south = position(-50, -50)
    east, north = position(150, 200)
    area = BoundingBox(west, south, east, north)
    heatmap = heatmap_segments(session, ALL, area, CLOSEST_ZOOM)
    assert heatmap.segments
    assert max(segment_length_m(segment) for segment in heatmap.segments) < 20  # 2 cells


def test_heatmap_area_and_filter_select_the_routes(session: Session) -> None:
    account_id = new_account(session)
    add_route_workout(session, account_id, east_line(200), day=1)
    add_route_workout(
        session, account_id, east_line(200, north_m=1000), day=2, activity_id=CYCLING_ACTIVITY_ID
    )
    west, south = position(-50, 900)
    east, north = position(250, 1100)
    area = BoundingBox(west, south, east, north)
    around_ride = heatmap_segments(session, ALL, area, CLOSEST_ZOOM)
    ride_latitude = position(0, 900)[1]
    assert around_ride.segments
    assert all(segment.start_latitude > ride_latitude for segment in around_ride.segments)
    walks = WorkoutFilter(sport_code="walking")
    walks_only = heatmap_segments(session, walks, box_around_origin(), CLOSEST_ZOOM)
    assert all(segment.start_latitude < position(0, 500)[1] for segment in walks_only.segments)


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
