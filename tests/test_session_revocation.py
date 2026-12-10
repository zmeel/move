"""A new password ends the other sessions: of a user in the database, and of the admin."""

import pytest
from sqlalchemy.orm import Session

from move.config import get_settings
from move.db.queries.users import set_password
from move.security.passwords import hash_password
from tests.user_helpers import admin_client, client_as, new_user

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
HTTP_SEE_OTHER = 303


def test_a_new_password_from_the_admin_logs_the_user_out(session: Session) -> None:
    user = new_user(session, "piet")
    client = client_as(session, "piet")
    assert client.get("/workouts").status_code == 200
    set_password(session, user, "nieuw-tijdelijk-1", must_change=True)
    response = client.get("/workouts", follow_redirects=False)
    assert response.status_code == HTTP_SEE_OTHER and response.headers["location"].startswith(
        "/login"
    )


def test_a_new_admin_password_hash_logs_the_admin_out(session: Session, monkeypatch) -> None:
    client = admin_client(session)
    assert client.get("/settings").status_code == 200
    monkeypatch.setenv("MOVE_ADMIN_PASSWORD_HASH", hash_password("een-nieuw-wachtwoord"))
    get_settings.cache_clear()
    assert client.get("/settings", follow_redirects=False).status_code == HTTP_SEE_OTHER
