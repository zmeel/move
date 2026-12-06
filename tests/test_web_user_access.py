"""What a user sees: only their own accounts and workouts, unless they may see everything."""

import pytest
from sqlalchemy.orm import Session

from move.db.models import Account
from move.db.queries.accounts import create_account
from tests.geo_helpers import add_route_workout, east_line
from tests.user_helpers import admin_client, client_as, new_user
from tests.web_helpers import csrf_from

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
ROUTE_LENGTH_M = 500.0
ROUTES_APART_M = 2_000.0


@pytest.fixture
def people(session: Session) -> dict[str, int]:
    """An account of the admin and one of user 'piet', each with one workout."""
    piet = new_user(session, "piet")
    admin_account = create_account(session, "Mijn account", "fake-key").id
    piet_account = create_account(session, "Piets account", "fake-key", piet.id).id
    admin_workout = add_route_workout(session, admin_account, east_line(ROUTE_LENGTH_M), day=1)
    piet_route = east_line(ROUTE_LENGTH_M, north_m=ROUTES_APART_M)
    piet_workout = add_route_workout(session, piet_account, piet_route, day=2)
    return {
        "piet": piet.id,
        "admin_account": admin_account,
        "piet_account": piet_account,
        "admin_workout": admin_workout,
        "piet_workout": piet_workout,
    }


def listed_workout_ids(client) -> set[int]:
    """The ids of the workouts the API lists for this client."""
    return {item["id"] for item in client.get("/api/workouts").json()["workouts"]}


def test_user_sees_only_own_workouts(session: Session, people) -> None:
    client = client_as(session, "piet")
    assert listed_workout_ids(client) == {people["piet_workout"]}
    assert client.get(f"/workouts/{people['admin_workout']}").status_code == 404
    assert client.get(f"/api/workouts/{people['admin_workout']}/route").status_code == 404
    assert client.get(f"/api/workouts/{people['piet_workout']}/route").status_code == 200


def test_map_dashboard_and_filters_show_only_own_accounts(session: Session, people) -> None:
    client = client_as(session, "piet")
    assert client.get("/api/map/summary").json()["route_count"] == 1
    for page in ("/map", "/workouts", "/analyses", "/"):
        text = client.get(page).text
        assert "Mijn account" not in text, page


def test_user_manages_only_own_accounts(session: Session, people) -> None:
    client = client_as(session, "piet")
    page = client.get("/accounts").text
    assert "Piets account" in page and "Mijn account" not in page
    assert client.get(f"/accounts/{people['admin_account']}").status_code == 404
    form = {"csrf_token": csrf_from(client, "/accounts/new")}
    assert client.post(f"/accounts/{people['admin_account']}/sync", data=form).status_code == 404


def test_user_who_may_see_all_sees_all_workouts(session: Session, people) -> None:
    admin = admin_client(session)
    form = {f"see_all_{people['piet']}": "on", "csrf_token": csrf_from(admin, "/settings")}
    admin.post("/settings/users/access", data=form)
    client = client_as(session, "piet")
    assert listed_workout_ids(client) == {people["admin_workout"], people["piet_workout"]}
    assert client.get(f"/accounts/{people['admin_account']}").status_code == 404


def test_admin_sees_and_manages_everything(session: Session, people) -> None:
    client = admin_client(session)
    assert listed_workout_ids(client) == {people["admin_workout"], people["piet_workout"]}
    page = client.get("/accounts").text
    assert "Piets account" in page and "<td>piet</td>" in page
    assert client.get(f"/accounts/{people['piet_account']}").status_code == 200


def add_account(client, name: str, owner: str) -> None:
    """Submit the form for a new account with a chosen owner."""
    form = {"display_name": name, "session_key": "fake-key", "is_active": "on", "owner": owner}
    form["csrf_token"] = csrf_from(client, "/accounts/new")
    assert client.post("/accounts", data=form, follow_redirects=False).status_code == 303


def test_user_adds_an_account_that_is_always_their_own(session: Session, people) -> None:
    klaas = new_user(session, "klaas")
    add_account(client_as(session, "piet"), "Tweede account", owner=str(klaas.id))
    account = session.query(Account).filter_by(display_name="Tweede account").one()
    assert account.user_id == people["piet"]


def test_admin_adds_an_account_for_a_user(session: Session, people) -> None:
    add_account(admin_client(session), "Voor Piet", owner=str(people["piet"]))
    assert "Voor Piet" in client_as(session, "piet").get("/accounts").text
