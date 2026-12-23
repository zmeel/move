"""Inspiration in a plan: found when near, shown to everyone of the plan, never a part of it."""

from dataclasses import dataclass

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from move.db.queries.inspiration import own_inspirations
from move.db.queries.plan_days import day_rows
from move.db.queries.plans import create_plan
from tests.inspiration_helpers import FAR_FILE, NEAR_FILE
from tests.test_web_inspiration import upload
from tests.test_web_plans import post, start_plan
from tests.user_helpers import admin_client, client_as, new_user
from tests.web_helpers import csrf_from

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]


@dataclass
class SharedPlan:
    """A plan of the admin, shared with 'maatje', who has an inspiration route near it."""

    maker: TestClient
    friend: TestClient
    url: str
    near_id: int

    def section(self, client: TestClient, page: str = "") -> str:
        """The section Inspiratie of the plan (or of a page below it)."""
        text = client.get(self.url + page).text
        return text.split('<section id="inspiration"')[1].split("</section>")[0]


@pytest.fixture
def shared(session: Session) -> SharedPlan:
    """The plan and both people; the collection of maatje also has a route far away."""
    maker, member = admin_client(session), new_user(session, "maatje")
    url = f"/plans/{start_plan(maker, session)}"
    post(maker, f"{url}/sharing", {f"member_{member.id}": "on"})
    friend = client_as(session, "maatje")
    upload(friend, NEAR_FILE, FAR_FILE)
    routes = {row.name: row.id for row in own_inspirations(session, member.id)}
    return SharedPlan(maker, friend, url, routes["Naar het noorden"])


def show(shared: SharedPlan, client: TestClient, **fields: str):
    """Show the route near the plan."""
    return post(
        client, f"{shared.url}/inspiration/show", {"inspiration_id": shared.near_id, **fields}
    )


def test_a_route_near_the_plan_is_offered_to_its_owner_only(shared: SharedPlan) -> None:
    section = shared.section(shared.friend)
    assert "In de buurt (1)" in section and "Naar het noorden" in section
    assert "km in de buurt" in section
    assert "Ver weg" in section.split("Andere inspiratie kiezen")[1]
    assert "Naar het noorden" not in shared.section(shared.maker)
    assert show(shared, shared.maker).status_code == 404


def test_what_a_plan_shows_everyone_sees_on_every_map(session, shared: SharedPlan) -> None:
    assert show(shared, shared.friend).headers["location"] == f"{shared.url}#inspiration"
    assert "van maatje" in shared.section(shared.maker)
    day_id = day_rows(session, int(shared.url.rsplit("/", 1)[1]))[0].id
    day_url = f"/api{shared.url}/days/{day_id}/editor/map"
    maps = (f"/map?day={day_id}", "/map", "/draw/map")
    for url in (*(f"/api{shared.url}{path}" for path in maps), day_url):
        data = shared.maker.get(url).json()
        assert [route["name"] for route in data["inspirations"]] == ["Naar het noorden"], url
    assert len(shared.maker.get(f"/api{shared.url}/map").json()["days"]) == 2
    assert "Naar het noorden" not in shared.maker.get(f"{shared.url}/gpx").text


def test_only_the_owner_or_the_maker_takes_it_out(session, shared: SharedPlan) -> None:
    other = new_user(session, "derde")
    members = {f"member_{user_id}": "on" for user_id in (other.id, other.id - 1)}
    post(shared.maker, f"{shared.url}/sharing", members)
    show(shared, shared.friend)
    hide_url = f"{shared.url}/inspiration/{shared.near_id}/hide"
    third = client_as(session, "derde")
    assert "Uitzetten" not in shared.section(third)
    assert post(third, hide_url, {}).status_code == 403
    assert post(shared.maker, hide_url, {}).status_code == 303
    assert post(shared.maker, hide_url, {}).status_code == 303  # gone already
    assert "In de buurt (1)" in shared.section(shared.friend)


def test_the_page_of_a_day_offers_what_is_near_that_day(session, shared: SharedPlan) -> None:
    day_id = day_rows(session, int(shared.url.rsplit("/", 1)[1]))[1].id
    assert "In de buurt (1)" in shared.section(shared.friend, f"/days/{day_id}")
    response = show(shared, shared.friend, day_id=str(day_id))
    assert response.headers["location"] == f"{shared.url}/days/{day_id}#inspiration"
    assert "Uitzetten" in shared.section(shared.friend, f"/days/{day_id}")


def test_a_plan_without_days_can_show_any_route(session: Session, shared: SharedPlan) -> None:
    plan_id = create_plan(session, "Leeg", None).id
    upload(shared.maker, FAR_FILE)
    route_id = own_inspirations(session, None)[0].id
    page = shared.maker.get(f"/plans/{plan_id}").text
    assert "Andere inspiratie kiezen" in page and "In de buurt" not in page
    post(shared.maker, f"/plans/{plan_id}/inspiration/show", {"inspiration_id": str(route_id)})
    data = shared.maker.get(f"/api/plans/{plan_id}/draw/map").json()
    assert [route["id"] for route in data["inspirations"]] == [route_id]


def test_a_page_gets_only_the_section_and_the_routes(session: Session, shared: SharedPlan) -> None:
    day_id = day_rows(session, int(shared.url.rsplit("/", 1)[1]))[0].id
    form = {"inspiration_id": shared.near_id, "day_id": day_id}
    form["csrf_token"] = csrf_from(shared.friend, "/plans")
    in_background = {"Accept": "application/json"}
    url = f"{shared.url}/inspiration"
    shown = shared.friend.post(f"{url}/show", data=form, headers=in_background).json()
    assert [route["id"] for route in shown["inspirations"]] == [shared.near_id]
    assert "Uitzetten" in shown["section"] and f'name="day_id" value="{day_id}"' in shown["section"]
    assert "<html" not in shown["section"]
    hide_url = f"{url}/{shared.near_id}/hide"
    hidden = shared.friend.post(hide_url, data=form, headers=in_background).json()
    assert hidden["inspirations"] == [] and "In de buurt (1)" in hidden["section"]
