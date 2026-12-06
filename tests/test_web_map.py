"""The map page and its JSON endpoints, on synthetic straight routes."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from move.web.sport_colors import SPORT_COLORS
from tests.geo_helpers import add_route_workout, east_line, new_account, position
from tests.web_helpers import client_for, log_in

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]


@pytest.fixture
def client(session: Session) -> TestClient:
    """A logged-in client with two walks on the same line (one with 30 points, one with 2)."""
    account_id = new_account(session)
    add_route_workout(session, account_id, east_line(300), day=1)
    add_route_workout(session, account_id, east_line(300, steps=30), day=2)
    test_client = client_for(session)
    log_in(test_client)
    return test_client


def visible_area() -> str:
    """The bbox parameter for a view around the synthetic routes."""
    west, south = position(-500, -500)
    east, north = position(800, 500)
    return f"{west},{south},{east},{north}"


def test_map_page_has_filters_view_switch_and_glow_layer(client: TestClient) -> None:
    page = client.get("/map").text
    assert 'id="overview-map"' in page and 'name="view-mode"' in page and 'name="sport"' in page
    assert "glow_layer.js" in page and "map_page.js" in page
    assert client.get("/static/js/glow_layer.js").status_code == 200


def test_map_page_has_view_options_for_line_width_and_route_colour(client: TestClient) -> None:
    page = client.get("/map").text
    assert 'class="full-screen"' in page and 'class="map-sidebar"' in page
    assert 'id="line-width-heatmap"' in page and 'id="line-width-lines"' in page
    assert 'name="route-color" value="sport"' in page and 'name="route-color" value="route"' in page
    assert "map_view_options.js" in page


def test_map_page_knows_the_sport_colours(client: TestClient) -> None:
    page = client.get("/map").text
    assert "data-sport-colors=" in page and SPORT_COLORS["walking"] in page


def test_summary_reports_overlap_so_the_page_starts_with_the_heatmap(client: TestClient) -> None:
    summary = client.get("/api/map/summary").json()
    assert summary["route_count"] == 2 and summary["overlapping"]
    assert client.get("/api/map/summary?sport=cycling").json() == {
        "route_count": 0,
        "overlapping": False,
        "bounds": None,
    }


def test_heatmap_counts_both_walks_on_shared_segments(client: TestClient) -> None:
    heatmap = client.get(f"/api/map/heatmap?bbox={visible_area()}&zoom=18").json()
    assert heatmap["cell_size_m"] == 10.0 and heatmap["max_workouts"] == 2
    start_latitude, start_longitude, end_latitude, end_longitude, workouts = heatmap["segments"][0]
    assert start_latitude == pytest.approx(45.0, abs=0.01) and workouts == 2
    assert end_longitude != start_longitude


def test_routes_come_as_geojson_features_newest_first(client: TestClient) -> None:
    collection = client.get(f"/api/map/routes?bbox={visible_area()}&zoom=15").json()
    assert collection["type"] == "FeatureCollection" and not collection["truncated"]
    starts = [feature["properties"]["start_time"] for feature in collection["features"]]
    assert starts == sorted(starts, reverse=True) and len(starts) == 2
    sports = {feature["properties"]["sport_code"] for feature in collection["features"]}
    assert sports == {"walking"}


def test_zoom_outside_the_tile_levels_is_refused(client: TestClient) -> None:
    assert client.get("/api/map/heatmap?zoom=30").status_code == 422
