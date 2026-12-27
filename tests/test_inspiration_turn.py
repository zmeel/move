"""Turning an inspiration route around: its line, climbing, profile and the page Inspiratie."""

import pytest
from sqlalchemy.orm import Session

from move.db.queries.inspiration import own_inspiration, own_inspiration_lines, own_inspirations
from move.db.queries.inspiration_profile import inspiration_profile_points
from move.planning.import_inspiration import import_inspirations
from move.planning.turn_inspiration import climbing_m, turn_inspiration
from move.web.api.geojson_lines import lat_lon_lines
from tests.gpx_helpers import gpx_file, track_xml
from tests.inspiration_helpers import FAR_FILE, LONG_FILE, NEAR_FILE, STAGE_LINES, STAGES_M
from tests.test_web_inspiration import PAGE, upload
from tests.test_web_plans import post
from tests.user_helpers import admin_client, client_as, new_user

TURNED_STAGES = [line[::-1] for line in STAGE_LINES[::-1]]
# Up from 10 to 60 m and down to 30 m: 50 m of climbing, and 30 m the other way.
HILL = track_xml("Heuvel", [(50.0, 4.0, 10.0), (50.1, 4.0, 60.0), (50.2, 4.0, 30.0)])
HILL_FILE = ("heuvel.gpx", gpx_file(HILL))


def turned_only_route(session: Session, *files: tuple[str, bytes]) -> int:
    """Import the files as one route of the admin and turn it around; its id."""
    import_inspirations(session, list(files), None)
    (row,) = own_inspirations(session, None)
    turn_inspiration(session, own_inspiration(session, row.id, None))
    session.flush()
    return row.id


def test_climbing_is_counted_per_part() -> None:
    # 60 -> 10 climbs nothing, 30 -> 60 -> 10 climbs 30 m; from 10 to 30 is the gap.
    assert climbing_m([[60.0, 10.0], [30.0, 60.0, 10.0]]) == pytest.approx(30.0)
    assert climbing_m([]) is None


@pytest.mark.integration
def test_a_route_with_stages_turns_as_a_whole(session: Session) -> None:
    route_id = turned_only_route(session, LONG_FILE)
    lines = dict(own_inspiration_lines(session, None, 0.00005))
    assert lat_lon_lines(lines[route_id]) == TURNED_STAGES
    (row,) = own_inspirations(session, None)
    assert row.distance_m == pytest.approx(STAGES_M, rel=0.002)
    assert (row.part_count, row.ascent_m) == (3, 0.0)  # both stages with elevations go down
    points = inspiration_profile_points(session, route_id)
    assert [point.elevation_m for point in points] == [130.0, 100.0, 60.0, 10.0]


@pytest.mark.integration
def test_the_climbing_is_that_of_the_other_way_and_twice_is_back(session: Session) -> None:
    route_id = turned_only_route(session, HILL_FILE)
    assert own_inspirations(session, None)[0].ascent_m == pytest.approx(30.0)
    turn_inspiration(session, own_inspiration(session, route_id, None))
    session.flush()
    assert own_inspirations(session, None)[0].ascent_m == pytest.approx(50.0)
    points = inspiration_profile_points(session, route_id)
    assert [point.elevation_m for point in points] == [10.0, 60.0, 30.0]


@pytest.mark.integration
def test_a_route_without_elevations_keeps_unknown_climbing(session: Session) -> None:
    turned_only_route(session, FAR_FILE)
    assert own_inspirations(session, None)[0].ascent_m is None


@pytest.mark.integration
@pytest.mark.usefixtures("configured")
def test_the_page_turns_a_route_with_and_without_its_script(session: Session) -> None:
    client = admin_client(session)
    upload(client, HILL_FILE, NEAR_FILE)
    ids = {row.name: row.id for row in own_inspirations(session, None)}
    url = f"{PAGE}/{ids['Heuvel']}/turn"
    assert f'action="{url}"' in client.get(PAGE).text
    client.headers["accept"] = "application/json"
    data = post(client, url, {}).json()
    assert data["coordinates"] == [[[50.2, 4.0], [50.0, 4.0]]]  # simplified
    assert data["numbers"].endswith("↑ 30 m")
    client.headers["accept"] = "text/html"
    assert post(client, url, {}).headers["location"] == f"{PAGE}#inspiration-{ids['Heuvel']}"
    assert "Heuvel loopt nu andersom." in client.get(PAGE).text


@pytest.mark.integration
@pytest.mark.usefixtures("configured")
def test_only_the_owner_turns_a_route(session: Session) -> None:
    upload(admin_client(session), NEAR_FILE)
    new_user(session, "maatje")
    route_id = own_inspirations(session, None)[0].id
    assert post(client_as(session, "maatje"), f"{PAGE}/{route_id}/turn", {}).status_code == 404
