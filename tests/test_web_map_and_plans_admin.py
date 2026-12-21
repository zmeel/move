"""The admin makes a user who sees only the map and the plans; such a user owns no accounts."""

import pytest
from sqlalchemy.orm import Session

from move.db.queries.accounts import create_account
from move.db.queries.users import find_user
from tests.user_helpers import TEMPORARY_PASSWORD, admin_client, new_user
from tests.web_helpers import csrf_from

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]


def post_access(client, form: dict[str, str]):
    """Submit the form with what every user sees."""
    form["csrf_token"] = csrf_from(client, "/settings")
    return client.post("/settings/users/access", data=form, follow_redirects=False)


def test_admin_adds_a_user_who_sees_only_map_and_plans(session: Session) -> None:
    client = admin_client(session)
    form = {"username": "kees", "password": TEMPORARY_PASSWORD, "map_and_plans_only": "on"}
    form["csrf_token"] = csrf_from(client, "/settings")
    assert client.post("/settings/users", data=form, follow_redirects=False).status_code == 303
    assert find_user(session, "kees").map_and_plans_only


def test_admin_switches_a_user_without_accounts(session: Session) -> None:
    kees = new_user(session, "kees")
    client = admin_client(session)
    assert post_access(client, {f"map_and_plans_{kees.id}": "on"}).status_code == 303
    session.refresh(kees)
    assert kees.map_and_plans_only
    post_access(client, {})
    session.refresh(kees)
    assert not kees.map_and_plans_only


def test_a_user_with_accounts_is_not_switched(session: Session) -> None:
    piet = new_user(session, "piet")
    create_account(session, "Piets account", "fake-key", piet.id)
    client = admin_client(session)
    post_access(client, {f"map_and_plans_{piet.id}": "on", f"see_all_{piet.id}": "on"})
    session.refresh(piet)
    assert not piet.map_and_plans_only and not piet.can_see_all  # nothing saved
    assert "heeft nog Sports Tracker-accounts" in client.get("/settings").text


def test_an_account_cannot_be_given_to_such_a_user(session: Session) -> None:
    kees = new_user(session, "kees", map_and_plans_only=True)
    client = admin_client(session)
    assert f'value="{kees.id}"' not in client.get("/accounts/new").text
    form = {"display_name": "Kees", "session_key": "fake-key", "owner": str(kees.id)}
    form["csrf_token"] = csrf_from(client, "/accounts/new")
    response = client.post("/accounts", data=form, follow_redirects=False)
    assert response.status_code != 303 and "Kies een bestaande gebruiker" in response.text
