"""The planning screen: start a plan with GPX, days, waypoints, notes, sharing and access."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from move.db.queries.plan_days import day_rows
from move.db.queries.plan_waypoints import waypoint_rows
from move.db.queries.plans import create_plan, visible_plans
from move.web.plan_forms import MAX_NOTES_LENGTH
from tests.gpx_helpers import TWO_DAYS
from tests.user_helpers import admin_client, client_as, new_user
from tests.web_helpers import csrf_from

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]


def post(client: TestClient, path: str, form: dict, files: dict | None = None):
    """Submit a form on the planning page with a valid CSRF token."""
    form = {**form, "csrf_token": csrf_from(client, "/plans")}
    return client.post(path, data=form, files=files, follow_redirects=False)


def start_plan(client: TestClient, session: Session, name: str = "Ardennen") -> int:
    """Create a plan through the form, with the two-day GPX file."""
    files = {"gpx": ("reis.gpx", TWO_DAYS, "application/gpx+xml")}
    response = post(client, "/plans", {"name": name}, files)
    assert response.status_code == 303
    return int(response.headers["location"].rsplit("/", 1)[1])


def test_new_plan_reads_the_gpx_into_days_and_waypoints(session: Session) -> None:
    client = admin_client(session)
    assert "Nieuwe planning" in client.get("/plans").text
    plan_id = start_plan(client, session)
    assert [day.name for day in day_rows(session, plan_id)] == ["Dag 1", "Dag 2"]
    assert [point.name for point in waypoint_rows(session, plan_id)] == ["Kampeerplek"]
    page = client.get(f"/plans/{plan_id}").text
    assert "2 dagen en 1 waypoint toegevoegd" in page
    assert "Dag 1" in page and "Kampeerplek" in page


def test_others_cannot_see_a_plan_until_it_is_shared(session: Session) -> None:
    owner, friend = new_user(session, "maker"), new_user(session, "maatje")
    plan = create_plan(session, "Prive", owner.id)
    friend_client = client_as(session, "maatje")
    assert friend_client.get(f"/plans/{plan.id}").status_code == 404
    assert friend_client.get(f"/api/plans/{plan.id}/map").status_code == 404
    owner_client = client_as(session, "maker")
    form = {f"member_{friend.id}": "on"}
    assert post(owner_client, f"/plans/{plan.id}/sharing", form).status_code == 303
    assert friend_client.get(f"/plans/{plan.id}").status_code == 200
    assert [p.id for p in visible_plans(session, friend.id)] == [plan.id]


def test_only_the_owner_shares_or_deletes(session: Session) -> None:
    owner, friend = new_user(session, "maker"), new_user(session, "maatje")
    plan = create_plan(session, "Samen", owner.id)
    plan_id = plan.id
    post(client_as(session, "maker"), f"/plans/{plan_id}/sharing", {f"member_{friend.id}": "on"})
    friend_client = client_as(session, "maatje")
    assert post(friend_client, f"/plans/{plan_id}/delete", {}).status_code == 403
    assert post(friend_client, f"/plans/{plan_id}/sharing", {}).status_code == 403
    response = post(friend_client, f"/plans/{plan_id}/name", {"name": "Samen op pad"})
    assert response.status_code == 303 and plan.name == "Samen op pad"
    assert post(client_as(session, "maker"), f"/plans/{plan_id}/delete", {}).status_code == 303
    assert visible_plans(session, owner.id) == []


def test_waypoint_needs_a_place_on_the_map(session: Session) -> None:
    client = admin_client(session)
    plan_id = create_plan(session, "Waypoints", None).id
    form = {"category": "bakery", "name": "Bakker", "note": "Open vanaf 7 uur"}
    refused = post(client, f"/plans/{plan_id}/waypoints", form)
    assert refused.status_code == 400
    assert "Klik eerst op de kaart" in refused.text
    added = post(client, f"/plans/{plan_id}/waypoints", form | {"lat": "50.1", "lon": "5.2"})
    assert added.status_code == 303
    point = waypoint_rows(session, plan_id)[0]
    assert (point.category, point.note, point.lat, point.created_by) == (
        "bakery", "Open vanaf 7 uur", pytest.approx(50.1), "admin",
    )  # fmt: skip


def test_waypoint_can_be_changed_and_deleted(session: Session) -> None:
    client = admin_client(session)
    plan_id = start_plan(client, session)
    point_id = waypoint_rows(session, plan_id)[0].id
    form = {"category": "lodging", "name": "Hotel", "note": ""}
    post(client, f"/plans/{plan_id}/waypoints/{point_id}", form)
    assert waypoint_rows(session, plan_id)[0].category == "lodging"
    post(client, f"/plans/{plan_id}/waypoints/{point_id}/delete", {})
    assert waypoint_rows(session, plan_id) == []


def test_notes_of_someone_else_are_not_overwritten(session: Session) -> None:
    client = admin_client(session)
    plan_id = create_plan(session, "Notities", None).id
    first = post(client, f"/plans/{plan_id}/notes", {"notes": "Tent mee", "notes_version": "0"})
    assert first.status_code == 303
    late = post(client, f"/plans/{plan_id}/notes", {"notes": "Geen tent", "notes_version": "0"})
    assert late.status_code == 409
    assert "intussen opgeslagen" in late.text
    assert "Tent mee" in late.text and "Geen tent" in late.text


def test_a_too_long_text_keeps_the_version_that_was_read(session: Session) -> None:
    client = admin_client(session)
    plan_id = create_plan(session, "Notities", None).id
    post(client, f"/plans/{plan_id}/notes", {"notes": "Tent mee", "notes_version": "0"})
    too_long = {"notes": "x" * (MAX_NOTES_LENGTH + 1), "notes_version": "0"}
    refused = post(client, f"/plans/{plan_id}/notes", too_long)
    assert refused.status_code == 400
    assert 'name="notes_version" value="0"' in refused.text


def test_days_can_be_renamed_reordered_and_deleted(session: Session) -> None:
    client = admin_client(session)
    plan_id = start_plan(client, session)
    first, second = day_rows(session, plan_id)
    post(client, f"/plans/{plan_id}/days/{first.id}/name", {"name": "Heenreis"})
    post(client, f"/plans/{plan_id}/days/{second.id}/move", {"direction": "up"})
    assert [day.name for day in day_rows(session, plan_id)] == ["Dag 2", "Heenreis"]
    post(client, f"/plans/{plan_id}/days/{second.id}/delete", {})
    assert [day.name for day in day_rows(session, plan_id)] == ["Heenreis"]


def test_map_data_has_lines_as_lat_lon_and_waypoints(session: Session) -> None:
    client = admin_client(session)
    plan_id = start_plan(client, session)
    data = client.get(f"/api/plans/{plan_id}/map").json()
    assert [day["number"] for day in data["days"]] == [1, 2]
    assert data["days"][0]["coordinates"][0] == [50.0, 4.0]
    assert data["waypoints"][0]["symbol"] == "⛺"
    assert 'href="/plans"' in client.get(f"/plans/{plan_id}").text  # in the menu
