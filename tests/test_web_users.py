"""Users besides the admin: added on the settings page, temporary password, reset, delete."""

import pytest
from sqlalchemy.orm import Session

from move.db.queries.accounts import create_account
from move.db.queries.users import find_user
from tests.user_helpers import TEMPORARY_PASSWORD, admin_client, client_as, new_user
from tests.web_helpers import client_for, csrf_from, log_in

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
NEW_PASSWORD = "nog-een-nieuw-1"


def test_admin_adds_a_user_with_a_temporary_password(session: Session) -> None:
    client = admin_client(session)
    form = {"username": "Piet", "password": TEMPORARY_PASSWORD}
    form["csrf_token"] = csrf_from(client, "/settings")
    response = client.post("/settings/users", data=form, follow_redirects=False)
    assert response.status_code == 303
    assert find_user(session, "piet").must_change_password
    assert "<td>piet</td>" in client.get("/settings").text


def test_a_username_is_used_only_once(session: Session) -> None:
    new_user(session, "piet")
    client = admin_client(session)
    form = {"username": "PIET", "password": TEMPORARY_PASSWORD}
    form["csrf_token"] = csrf_from(client, "/settings")
    response = client.post("/settings/users", data=form)
    assert response.status_code == 400 and "Deze gebruiker bestaat al." in response.text


def test_temporary_password_must_be_replaced_first(session: Session) -> None:
    new_user(session, "piet", ready=False)
    client = client_as(session, "piet", TEMPORARY_PASSWORD)
    response = client.get("/workouts", follow_redirects=False)
    assert response.status_code == 303 and response.headers["location"] == "/password"
    assert client.get("/api/workouts").status_code == 403
    assert "tijdelijk wachtwoord" in client.get("/password").text


def test_user_chooses_a_new_password(session: Session) -> None:
    user = new_user(session, "piet", ready=False)
    client = client_as(session, "piet", TEMPORARY_PASSWORD)
    form = {"current_password": TEMPORARY_PASSWORD, "new_password": NEW_PASSWORD}
    form.update(repeat_password=NEW_PASSWORD, csrf_token=csrf_from(client, "/password"))
    assert client.post("/password", data=form, follow_redirects=False).status_code == 303
    assert not user.must_change_password
    assert client.get("/workouts").status_code == 200
    assert log_in(client_for(session), TEMPORARY_PASSWORD, username="piet").status_code == 200


def test_wrong_current_password_is_refused(session: Session) -> None:
    new_user(session, "piet")
    client = client_as(session, "piet")
    form = {"current_password": "fout-fout-fout", "new_password": NEW_PASSWORD}
    form.update(repeat_password=NEW_PASSWORD, csrf_token=csrf_from(client, "/password"))
    response = client.post("/password", data=form)
    assert response.status_code == 422 and "Het huidige wachtwoord klopt niet." in response.text


def test_only_the_admin_opens_the_settings(session: Session) -> None:
    new_user(session, "piet")
    client = client_as(session, "piet")
    assert "Instellingen" not in client.get("/workouts").text
    assert client.get("/settings").status_code == 403
    form = {"username": "klaas", "password": TEMPORARY_PASSWORD}
    form["csrf_token"] = csrf_from(client, "/password")
    assert client.post("/settings/users", data=form).status_code == 403


def test_admin_resets_a_forgotten_password(session: Session) -> None:
    user = new_user(session, "piet")
    client = admin_client(session)
    form = {"password": NEW_PASSWORD, "csrf_token": csrf_from(client, "/settings")}
    client.post(f"/settings/users/{user.id}/password", data=form)
    assert user.must_change_password
    assert log_in(client_for(session), NEW_PASSWORD, username="piet").status_code == 303


def test_user_with_accounts_is_not_deleted(session: Session) -> None:
    user = new_user(session, "piet")
    create_account(session, "Piets account", "fake-key", user.id)
    client = admin_client(session)
    form = {"csrf_token": csrf_from(client, "/settings")}
    page = client.post(f"/settings/users/{user.id}/delete", data=form).text
    assert "heeft nog accounts" in page and find_user(session, "piet") is not None


def test_deleted_user_is_logged_out_at_once(session: Session) -> None:
    user = new_user(session, "piet")
    piet = client_as(session, "piet")
    client = admin_client(session)
    form = {"csrf_token": csrf_from(client, "/settings")}
    client.post(f"/settings/users/{user.id}/delete", data=form)
    assert find_user(session, "piet") is None
    assert piet.get("/workouts", follow_redirects=False).headers["location"].startswith("/login")


def test_admin_password_is_not_changed_in_the_app(session: Session) -> None:
    client = admin_client(session)
    response = client.get("/password", follow_redirects=False)
    assert response.status_code == 303 and response.headers["location"] == "/"
    assert "staat in .env" in client.get("/").text


def test_name_with_space_accent_and_quote_logs_in_and_is_escaped(session: Session) -> None:
    new_user(session, "rené o'brien")
    assert client_as(session, "René O'Brien").get("/workouts").status_code == 200
    page = admin_client(session).get("/settings").text
    assert 'data-confirm="Gebruiker rené o&#39;brien verwijderen?"' in page
