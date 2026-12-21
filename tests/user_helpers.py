"""Helpers for tests with users besides the admin: create them and log in as them."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from move.db.models import User
from move.db.queries.users import create_user, set_password
from tests.web_helpers import client_for, log_in

TEMPORARY_PASSWORD = "tijdelijk-123"
USER_PASSWORD = "eigen-wachtwoord-1"


def new_user(
    session: Session, username: str, ready: bool = True, map_and_plans_only: bool = False
) -> User:
    """A user; `ready` means the temporary password has already been replaced."""
    user = create_user(session, username, TEMPORARY_PASSWORD, map_and_plans_only)
    if ready:
        set_password(session, user, USER_PASSWORD, must_change=False)
    return user


def client_as(session: Session, username: str, password: str = USER_PASSWORD) -> TestClient:
    """A client logged in as a user, on the rolled-back test session."""
    client = client_for(session)
    response = log_in(client, password=password, username=username)
    assert response.status_code == 303, f"login of {username} failed"
    return client


def admin_client(session: Session) -> TestClient:
    """A client logged in as the admin."""
    client = client_for(session)
    log_in(client)
    return client
