"""The planning screen: split a day on the map, join it again, delete selected waypoints."""

import pytest
from sqlalchemy.orm import Session

from move.db.queries.plan_days import day_rows
from move.db.queries.plan_waypoints import waypoint_rows
from tests.test_web_plans import post, start_plan
from tests.user_helpers import admin_client

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]


def test_day_is_split_where_the_route_was_clicked_and_joined_again(session: Session) -> None:
    client = admin_client(session)
    plan_id = start_plan(client, session)
    first = day_rows(session, plan_id)[0]
    response = post(client, f"/plans/{plan_id}/days/{first.id}/split", {"lat": "50", "lon": "4.01"})
    assert response.headers["location"] == f"/plans/{plan_id}/days/{first.id}"
    names = [day.name for day in day_rows(session, plan_id)]
    assert names == ["Dag 1 (deel 1)", "Dag 1 (deel 2)", "Dag 2"]
    page = client.get(f"/plans/{plan_id}/days/{first.id}").text
    assert "Route gesplitst." in page and "Samenvoegen met volgende" in page
    post(client, f"/plans/{plan_id}/days/{first.id}/join", {})
    assert [day.name for day in day_rows(session, plan_id)] == ["Dag 1", "Dag 2"]


def test_split_without_a_place_on_the_route_is_refused(session: Session) -> None:
    client = admin_client(session)
    plan_id = start_plan(client, session)
    first = day_rows(session, plan_id)[0]
    post(client, f"/plans/{plan_id}/days/{first.id}/split", {"lat": "", "lon": "4.01"})
    post(client, f"/plans/{plan_id}/days/{first.id}/split", {"lat": "52", "lon": "4.01"})
    page = client.get(f"/plans/{plan_id}/days/{first.id}").text
    assert page.count("Klik op de route om hem te splitsen.") >= 1
    assert len(day_rows(session, plan_id)) == 2


def test_ticked_waypoints_are_deleted_together(session: Session) -> None:
    client = admin_client(session)
    plan_id = start_plan(client, session)
    point = waypoint_rows(session, plan_id)[0]
    assert f'name="waypoint_{point.id}"' in client.get(f"/plans/{plan_id}").text
    nothing = post(client, f"/plans/{plan_id}/waypoint-selection/delete", {})
    assert nothing.status_code == 303
    assert "Vink eerst" in client.get(f"/plans/{plan_id}").text
    post(client, f"/plans/{plan_id}/waypoint-selection/delete", {f"waypoint_{point.id}": "on"})
    assert waypoint_rows(session, plan_id) == []
    assert "1 waypoint verwijderd." in client.get(f"/plans/{plan_id}").text
