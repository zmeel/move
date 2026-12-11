"""The page of one day of a plan: only that route, the links between days and its editing."""

from unittest.mock import ANY

import pytest
from sqlalchemy.orm import Session

from move.db.queries.plan_days import day_rows
from move.db.queries.plan_waypoints import waypoint_rows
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
    one_day = client.get(f"/api/plans/{plan_id}/map?day={second.id}").json()
    days = one_day["days"]
    assert [(day["id"], day["number"]) for day in days] == [(second.id, 2)]
    assert days[0]["distance_m"] == round(second.distance_m)
    assert [(day["number"], day["color"]) for day in one_day["other_days"]] == [(1, ANY)]
    assert client.get(f"/api/plans/{plan_id}/map").json()["other_days"] == []
    (profile,) = client.get(f"/api/plans/{plan_id}/profile?day={second.id}").json()["days"]
    assert profile["id"] == second.id and profile["start_m"] == 0


WAYPOINT = {"category": "bakery", "name": "Bakker Jansen", "note": "", "lat": "50.0", "lon": "4.01"}


def test_a_waypoint_added_on_the_day_page_returns_there(session: Session) -> None:
    client = admin_client(session)
    plan_id = start_plan(client, session)
    first = day_rows(session, plan_id)[0]
    day_url = f"/plans/{plan_id}/days/{first.id}"
    assert 'id="waypoint-form"' in client.get(day_url).text
    added = post(client, f"/plans/{plan_id}/waypoints", WAYPOINT | {"day_id": str(first.id)})
    assert added.headers["location"] == day_url
    assert "Bakker Jansen" in [point.name for point in waypoint_rows(session, plan_id)]
    assert "Waypoint Bakker Jansen toegevoegd." in client.get(day_url).text


def test_a_waypoint_added_on_the_plan_map_returns_to_the_map(session: Session) -> None:
    client = admin_client(session)
    plan_id = start_plan(client, session)
    added = post(client, f"/plans/{plan_id}/waypoints", WAYPOINT | {"back": "map"})
    assert added.headers["location"] == f"/plans/{plan_id}"
    assert "Waypoint Bakker Jansen toegevoegd." in client.get(f"/plans/{plan_id}").text


def test_a_refused_waypoint_shows_the_day_page_again(session: Session) -> None:
    client = admin_client(session)
    plan_id = start_plan(client, session)
    first = day_rows(session, plan_id)[0]
    form = WAYPOINT | {"day_id": str(first.id), "lat": ""}
    refused = post(client, f"/plans/{plan_id}/waypoints", form)
    assert refused.status_code == 400
    assert "Dag 1 van 2" in refused.text and "Kies eerst een plek" in refused.text
    assert 'value="Bakker Jansen"' in refused.text
    unknown_day = post(client, f"/plans/{plan_id}/waypoints", WAYPOINT | {"day_id": "0"})
    assert unknown_day.headers["location"] == f"/plans/{plan_id}#waypoints"
