"""The page of one day of a plan: only that route, the links between days and its editing."""

import pytest
from sqlalchemy.orm import Session

from move.db.queries.plan_days import day_rows
from move.db.queries.plans import create_plan
from tests.test_web_plans import post, start_plan
from tests.user_helpers import admin_client, client_as, new_user

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]


def test_day_page_shows_the_day_with_links_to_the_others(session: Session) -> None:
    client = admin_client(session)
    plan_id = start_plan(client, session)
    first, second = day_rows(session, plan_id)
    page = client.get(f"/plans/{plan_id}/days/{first.id}").text
    assert "Dag 1 van 2" in page and f'data-day-id="{first.id}"' in page
    assert f'href="/plans/{plan_id}/days/{second.id}" rel="next"' in page
    assert 'rel="prev"' not in page and "Samenvoegen met volgende" in page
    last = client.get(f"/plans/{plan_id}/days/{second.id}").text
    assert 'rel="prev"' in last and "Samenvoegen met volgende" not in last
    plan_page = client.get(f"/plans/{plan_id}").text
    assert f'href="/plans/{plan_id}/days/{first.id}"' in plan_page
    assert "Samenvoegen met volgende" not in plan_page  # editing happens on the day page


def test_day_page_is_only_for_days_of_a_visible_plan(session: Session) -> None:
    client = admin_client(session)
    plan_id = start_plan(client, session)
    other = create_plan(session, "Ander", None)
    first = day_rows(session, plan_id)[0]
    assert client.get(f"/plans/{other.id}/days/{first.id}").status_code == 404
    new_user(session, "vreemde")
    assert client_as(session, "vreemde").get(f"/plans/{plan_id}/days/{first.id}").status_code == 404


def test_edits_of_a_day_return_to_its_page_and_deleting_to_the_plan(session: Session) -> None:
    client = admin_client(session)
    plan_id = start_plan(client, session)
    first, second = day_rows(session, plan_id)
    renamed = post(client, f"/plans/{plan_id}/days/{first.id}/name", {"name": "Heenreis"})
    assert renamed.headers["location"] == f"/plans/{plan_id}/days/{first.id}"
    moved = post(client, f"/plans/{plan_id}/days/{second.id}/move", {"direction": "up"})
    assert moved.headers["location"] == f"/plans/{plan_id}/days/{second.id}"
    deleted = post(client, f"/plans/{plan_id}/days/{second.id}/delete", {})
    assert deleted.headers["location"] == f"/plans/{plan_id}#days"


def test_map_and_profile_can_be_limited_to_one_day(session: Session) -> None:
    client = admin_client(session)
    plan_id = start_plan(client, session)
    second = day_rows(session, plan_id)[1]
    days = client.get(f"/api/plans/{plan_id}/map?day={second.id}").json()["days"]
    assert [(day["id"], day["number"]) for day in days] == [(second.id, 2)]
    (profile,) = client.get(f"/api/plans/{plan_id}/profile?day={second.id}").json()["days"]
    assert profile["id"] == second.id and profile["start_m"] == 0


def test_waypoint_here_opens_the_plan_with_the_place_chosen(session: Session) -> None:
    client = admin_client(session)
    plan_id = start_plan(client, session)
    page = client.get(f"/plans/{plan_id}?lat=50.0&lon=4.01").text
    assert 'id="waypoint-lat" value="50.0"' in page and 'id="waypoint-lon" value="4.01"' in page
    assert 'id="waypoint-lat" value=""' in client.get(f"/plans/{plan_id}?lat=x&lon=4").text
