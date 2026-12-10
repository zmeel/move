"""Helpers for web tests: a configured app, a logged-in client and CSRF tokens."""

import re
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from move.config import get_settings
from move.db.session import get_session
from move.security.passwords import hash_password
from move.web.app import create_app
from move.web.login_throttle import LoginThrottle
from tests.sync_helpers import TEST_ENCRYPTION_KEY

ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "test-password"
ADMIN_PASSWORD_HASH = hash_password(ADMIN_PASSWORD)
CSRF_PATTERN = re.compile(r'name="csrf_token" value="([^"]+)"')


@pytest.fixture
def configured(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Fill in the settings that login needs: encryption key and admin password hash."""
    monkeypatch.setenv("MOVE_ENCRYPTION_KEY", TEST_ENCRYPTION_KEY)
    monkeypatch.setenv("MOVE_ADMIN_USERNAME", ADMIN_USERNAME)
    monkeypatch.setenv("MOVE_ADMIN_PASSWORD_HASH", ADMIN_PASSWORD_HASH)
    monkeypatch.setattr("move.web.routes.auth.FAILED_LOGIN_DELAY_S", 0)
    monkeypatch.setattr("move.web.routes.auth.login_throttle", LoginThrottle())
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def csrf_from(client: TestClient, path: str) -> str:
    """Open a page and return the CSRF token in its forms."""
    match = CSRF_PATTERN.search(client.get(path).text)
    assert match, f"no CSRF token on {path}"
    return match.group(1)


def log_in(
    client: TestClient,
    password: str = ADMIN_PASSWORD,
    next_path: str = "/",
    username: str = ADMIN_USERNAME,
):
    """Submit the login form (as the admin by default); redirects are not followed."""
    form = {"username": username, "password": password, "next_path": next_path}
    form["csrf_token"] = csrf_from(client, "/login")
    return client.post("/login", data=form, follow_redirects=False)


def client_for(session: Session | None = None) -> TestClient:
    """A test client; with a session, every request uses that (rolled back) session."""
    app = create_app()
    if session is not None:

        def shared_session() -> Iterator[Session]:
            yield session

        app.dependency_overrides[get_session] = shared_session
    return TestClient(app)
