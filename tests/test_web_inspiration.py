"""The page Inspiratie: uploading, describing and deleting the example routes of one person."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from move.db.queries.inspiration import own_inspirations
from move.planning.import_inspiration import JoinMode
from move.web.inspiration_forms import (
    MAX_INSPIRATION_NOTE_LENGTH,
    parse_inspiration_form,
    parse_joining,
)
from tests.inspiration_helpers import FAR_FILE, LONG_FILE, NEAR_FILE, STAGE_LINES
from tests.test_web_plans import post
from tests.user_helpers import admin_client, client_as, new_user

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
PAGE = "/plans/inspiration"


def upload(client: TestClient, *files: tuple[str, bytes], **fields: str) -> None:
    """Upload GPX files to the collection of whoever is logged in, with the fields of the form."""
    parts = [("gpx", (name, content, "application/gpx+xml")) for name, content in files]
    assert post(client, PAGE, fields, parts).headers["location"] == PAGE


def test_uploaded_routes_are_listed_and_drawn(session: Session) -> None:
    client = admin_client(session)
    upload(client, NEAR_FILE, FAR_FILE, ("kapot.gpx", b"geen xml"))
    page = client.get(PAGE).text
    assert "2 inspiratieroutes toegevoegd." in page
    assert "Niet ingelezen: kapot.gpx" in page
    assert "Naar het noorden" in page and "↑ 50 m" in page
    routes = client.get("/api/plans/inspiration/map").json()["routes"]
    assert {route["name"] for route in routes} == {"Naar het noorden", "Ver weg"}
    assert [50.0, 4.0] in [route["coordinates"][0][0] for route in routes]


def test_the_stages_of_a_file_are_one_route_with_gaps(session: Session) -> None:
    client = admin_client(session)
    upload(client, LONG_FILE)
    page = client.get(PAGE).text
    assert "1 inspiratieroute toegevoegd, uit 3 losse tochten." in page
    assert "33,4 km · ↑ 80 m · 3 etappes" in page and "samenvoegen tot één route?" not in page
    (route,) = client.get("/api/plans/inspiration/map").json()["routes"]
    assert (route["name"], route["coordinates"]) == ("langpad", STAGE_LINES)


def test_all_files_together_get_the_name_of_the_form(session: Session) -> None:
    upload(admin_client(session), LONG_FILE, FAR_FILE, joining="all", joined_name=" Lang pad ")
    assert [row.name for row in own_inspirations(session, None)] == ["Lang pad"]


def test_separate_stages_can_be_joined_later(session: Session) -> None:
    client = admin_client(session)
    upload(client, LONG_FILE, joining="separate")
    assert "3 routes uit langpad.gpx samenvoegen tot één route?" in client.get(PAGE).text
    route_id = own_inspirations(session, None)[0].id
    new_user(session, "maatje")
    friend = client_as(session, "maatje")
    assert post(friend, f"{PAGE}/{route_id}/join", {}).status_code == 404
    response = post(client, f"{PAGE}/{route_id}/join", {})
    (row,) = own_inspirations(session, None)
    assert response.headers["location"] == f"{PAGE}#inspiration-{row.id}"
    assert "3 routes uit langpad.gpx zijn nu één route." in client.get(PAGE).text
    assert (row.name, row.part_count) == ("langpad", 3)


def test_an_unknown_choice_joins_per_file() -> None:
    assert parse_joining({"joining": "anders"}).mode is JoinMode.PER_FILE
    assert parse_joining({"joining": "separate"}).mode is JoinMode.SEPARATE


def test_without_a_file_the_page_asks_for_one(session: Session) -> None:
    client = admin_client(session)
    upload(client)
    assert "Kies eerst een of meer GPX-bestanden." in client.get(PAGE).text


def test_name_note_and_link_can_be_changed(session: Session) -> None:
    client = admin_client(session)
    upload(client, NEAR_FILE)
    route_url = f"{PAGE}/{own_inspirations(session, None)[0].id}"
    form = {"name": "Noord", "note": "Mooi", "source_url": "https://example.org/route"}
    post(client, route_url, form)
    page = client.get(PAGE).text
    assert "Noord is opgeslagen." in page and 'href="https://example.org/route"' in page
    post(client, route_url, form | {"name": "Anders", "source_url": "javascript:alert(1)"})
    page = client.get(PAGE).text
    assert "De link moet beginnen met http:// of https://." in page
    assert "Anders" not in page and "javascript:alert" not in page


@pytest.mark.parametrize("url", ["ftp://example.org", "https://", "https://a b.nl", "http://[x"])
def test_only_web_links_are_accepted(url: str) -> None:
    form = {"name": "Noord", "note": "", "source_url": url}
    assert list(parse_inspiration_form(form).errors) == ["source_url"]


def test_the_page_has_street_view_and_the_profile_of_a_route(session: Session) -> None:
    client = admin_client(session)
    assert 'id="plan-profile"' not in client.get(PAGE).text  # nothing to choose yet
    upload(client, NEAR_FILE, FAR_FILE)
    page = client.get(PAGE).text
    assert "js/plan_street_view.js" in page and 'id="plan-profile"' in page
    ids = {row.name: row.id for row in own_inspirations(session, None)}
    (day,) = client.get(f"/api{PAGE}/{ids['Naar het noorden']}/profile").json()["days"]
    # 0.5 degrees of latitude is 55.6 km, climbing from 10 to 60 m.
    assert (day["name"], day["start_m"]) == ("Naar het noorden", 0)
    assert day["end_m"] == pytest.approx(55_600, rel=0.01)
    assert day["points"] == [[0, 10.0, 50.0, 4.0], [day["end_m"], 60.0, 50.5, 4.0]]
    (flat,) = client.get(f"/api{PAGE}/{ids['Ver weg']}/profile").json()["days"]
    assert flat["points"] == []


def test_a_name_is_required_and_a_note_has_a_limit() -> None:
    form = {"name": " ", "note": "x" * (MAX_INSPIRATION_NOTE_LENGTH + 1), "source_url": ""}
    assert set(parse_inspiration_form(form).errors) == {"name", "note"}


def test_a_collection_is_private_and_deleting_takes_it_away(session: Session) -> None:
    client = admin_client(session)
    upload(client, NEAR_FILE)
    route_url = f"{PAGE}/{own_inspirations(session, None)[0].id}"
    new_user(session, "maatje")
    friend = client_as(session, "maatje")
    assert "Naar het noorden" not in friend.get(PAGE).text
    assert friend.get("/api/plans/inspiration/map").json() == {"routes": []}
    assert friend.get(f"/api{route_url}/profile").status_code == 404
    assert post(friend, route_url, {"name": "Gekaapt"}).status_code == 404
    assert post(friend, route_url + "/delete", {}).status_code == 404
    post(client, route_url + "/delete", {})
    assert own_inspirations(session, None) == []


def test_a_user_of_map_and_plans_has_a_collection_too(session: Session) -> None:
    planner = new_user(session, "kees", map_and_plans_only=True)
    upload(client_as(session, "kees"), NEAR_FILE)
    assert [row.name for row in own_inspirations(session, planner.id)] == ["Naar het noorden"]
