"""Choosing a person on the map (everyone or one) and in the analyses (always one)."""

import pytest
from sqlalchemy.orm import Session

from move.db.queries.accounts import create_account
from move.db.queries.people import list_people
from tests.geo_helpers import add_route_workout, east_line
from tests.user_helpers import admin_client, client_as, new_user

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
ROUTE_LENGTH_M = 500.0
ROUTES_APART_M = 2_000.0
WHOLE_PERIOD = "from=2000-01-01&to=2030-12-31"


@pytest.fixture
def piet_id(session: Session) -> int:
    """The admin has one account with one walk; piet has two accounts with one walk each."""
    piet = new_user(session, "piet")
    mine = create_account(session, "Mijn account", "fake-key").id
    piet_run = create_account(session, "Piet hardlopen", "fake-key", piet.id).id
    piet_work = create_account(session, "Piet werk", "fake-key", piet.id).id
    add_route_workout(session, mine, east_line(ROUTE_LENGTH_M), day=1)
    add_route_workout(session, piet_run, east_line(ROUTE_LENGTH_M, north_m=ROUTES_APART_M), day=2)
    add_route_workout(session, piet_work, east_line(ROUTE_LENGTH_M), day=3)
    return piet.id


def analysed_count(client, query: str = "") -> int:
    """How many workouts the volume analysis looked at."""
    url = f"/api/analyses/volume?{WHOLE_PERIOD}&{query}"
    return sum(count for _, count in client.get(url).json()["source_counts"])


def person_field(page: str) -> str:
    """The HTML of the person select on a page."""
    return page.split('name="person"')[1].split("</select>", maxsplit=1)[0]


def test_people_are_named_after_their_accounts(session: Session, piet_id) -> None:
    names = [person.name for person in list_people(session, None)]
    assert names == ["Mijn account", "Piet hardlopen + Piet werk"]


def test_analyses_are_about_one_person_and_start_with_the_viewer(session: Session, piet_id) -> None:
    admin = admin_client(session)
    assert analysed_count(admin) == 1
    assert analysed_count(admin, f"person={piet_id}") == 2
    field = person_field(admin.get(f"/analyses?person={piet_id}").text)
    assert "Alle" not in field and f'value="{piet_id}" selected' in field


def test_the_map_shows_everyone_or_one_person(session: Session, piet_id) -> None:
    admin = admin_client(session)
    assert admin.get("/api/map/summary").json()["route_count"] == 3
    assert admin.get("/api/map/summary?person=admin").json()["route_count"] == 1
    assert admin.get(f"/api/map/summary?person={piet_id}").json()["route_count"] == 2
    assert '<option value="">Alle</option>' in person_field(admin.get("/map").text)


def test_who_sees_only_their_own_has_no_choice(session: Session, piet_id) -> None:
    piet = client_as(session, "piet")
    assert analysed_count(piet) == 2
    assert analysed_count(piet, "person=admin") == 2
    assert piet.get("/api/map/summary?person=admin").json()["route_count"] == 2
    assert 'name="person"' not in piet.get("/map").text
