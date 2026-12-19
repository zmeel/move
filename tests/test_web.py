"""The web app: login, CSRF protection and the health check."""

import re
from collections.abc import Iterator
from hashlib import sha256

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from move.db.session import get_session
from move.web.app import create_app
from move.web.auth import safe_next_path
from move.web.templating import STATIC_DIR, STATIC_FINGERPRINT_LENGTH
from tests.conftest import latest_revision
from tests.web_helpers import client_for, csrf_from, log_in

UNREACHABLE_DATABASE = "postgresql+psycopg://nobody:secret@127.0.0.1:1/missing"


def client_with_engine(engine: Engine) -> TestClient:
    """Return a test client whose database sessions use the given engine."""

    def session_override() -> Iterator[Session]:
        with Session(bind=engine) as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_session] = session_override
    return TestClient(app)


@pytest.mark.usefixtures("configured")
def test_pages_redirect_to_login_when_not_logged_in() -> None:
    response = client_for().get("/accounts", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/login?next=/accounts"


def test_login_page_is_dutch_and_names_missing_settings(monkeypatch) -> None:
    monkeypatch.setattr("move.web.routes.auth.missing_settings", lambda: ["MOVE_ENCRYPTION_KEY"])
    response = client_for().get("/login")
    assert '<html lang="nl">' in response.text
    assert "Inloggen" in response.text and "MOVE_ENCRYPTION_KEY" in response.text


@pytest.mark.usefixtures("configured")
def test_wrong_password_is_refused() -> None:
    response = log_in(client_for(), password="wrong")
    assert response.status_code == 200
    assert "Onjuiste naam of wachtwoord" in response.text


@pytest.mark.integration
@pytest.mark.usefixtures("configured")
def test_correct_login_opens_the_requested_page(session: Session) -> None:
    client = client_for(session)
    response = log_in(client, next_path="/accounts/new")
    assert response.status_code == 303
    assert response.headers["location"] == "/accounts/new"
    assert "Account toevoegen" in client.get("/accounts/new").text


@pytest.mark.usefixtures("configured")
def test_form_without_csrf_token_is_refused() -> None:
    client = client_for()
    log_in(client)
    response = client.post("/logout", data={}, follow_redirects=False)
    assert response.status_code == 403


@pytest.mark.usefixtures("configured")
def test_logout_ends_the_session() -> None:
    client = client_for()
    log_in(client)
    client.post("/logout", data={"csrf_token": csrf_from(client, "/login")})
    assert client.get("/accounts", follow_redirects=False).status_code == 303


@pytest.mark.parametrize(
    ("requested", "expected"),
    [
        ("/accounts", "/accounts"),
        ("/plans/3?day=2#map", "/plans/3?day=2#map"),
        ("//evil.example", "/"),
        ("https://evil.example", "/"),
        ("/\\evil.example", "/"),
        ("/accounts\r\nSet-Cookie: x=1", "/"),
        ("/\tevil", "/"),
        ("", "/"),
    ],
)
def test_after_login_only_local_pages_are_opened(requested, expected) -> None:
    assert safe_next_path(requested) == expected


def test_health_reports_unavailable_database() -> None:
    engine = create_engine(UNREACHABLE_DATABASE, connect_args={"connect_timeout": 2})
    response = client_with_engine(engine).get("/health")
    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "unavailable"}
    assert "secret" not in response.text


@pytest.mark.integration
def test_health_tells_anyone_only_that_move_works(engine: Engine) -> None:
    response = client_with_engine(engine).get("/health")
    assert response.status_code == 200 and response.json() == {"status": "ok"}


@pytest.mark.integration
@pytest.mark.usefixtures("configured")
def test_health_shows_postgis_and_schema_to_the_admin(engine: Engine) -> None:
    client = client_with_engine(engine)
    assert log_in(client).status_code == 303
    response = client.get("/health")
    assert response.status_code == 200 and response.json()["status"] == "ok"
    assert response.json()["postgis"].startswith("3.")
    assert response.json()["schema_revision"] == latest_revision()


@pytest.mark.usefixtures("configured")
def test_static_files_are_revalidated_so_a_new_version_shows_at_once() -> None:
    client = client_for()
    response = client.get("/static/style.css")
    assert response.status_code == 200 and response.headers["cache-control"] == "no-cache"
    unchanged = client.get("/static/style.css", headers={"if-none-match": response.headers["etag"]})
    assert unchanged.status_code == 304


@pytest.mark.usefixtures("configured")
def test_pages_link_static_files_with_a_fingerprint_of_their_content() -> None:
    """A changed style.css gets a new URL, so browsers cannot keep using an old copy."""
    content = (STATIC_DIR / "style.css").read_bytes()
    fingerprint = sha256(content).hexdigest()[:STATIC_FINGERPRINT_LENGTH]
    page = client_for().get("/login").text
    assert f'href="/static/style.css?v={fingerprint}"' in page


@pytest.mark.usefixtures("configured")
def test_behind_an_https_proxy_static_files_keep_the_scheme_of_the_page() -> None:
    """The app sees http behind the proxy; a path without scheme loads over https as well."""
    page = client_for().get("/login").text
    assert "http://" not in page and 'src="/static/vendor/htmx.min.js?v=' in page


@pytest.mark.usefixtures("configured")
def test_pages_show_the_logo_and_link_the_favicons() -> None:
    """The logo stands in the top bar; browsers get it as SVG and as PNG icons."""
    page = client_for().get("/login").text
    assert re.search(r'class="brand-logo" src="[^"]*/static/icons/logo\.svg\?v=', page)
    assert re.search(r'rel="icon" type="image/svg\+xml" href="[^"]*/static/icons/logo\.svg', page)
    assert re.search(r'rel="icon" type="image/png" sizes="32x32" href="[^"]*/favicon-32\.png', page)
    assert re.search(r'rel="apple-touch-icon" href="[^"]*/apple-touch-icon\.png', page)


@pytest.mark.usefixtures("configured")
@pytest.mark.parametrize(
    ("path", "media_type"),
    [
        ("icons/logo.svg", "image/svg+xml"),
        ("icons/favicon-32.png", "image/png"),
        ("icons/apple-touch-icon.png", "image/png"),
    ],
)
def test_logo_files_are_served_as_images(path: str, media_type: str) -> None:
    response = client_for().get(f"/static/{path}")
    assert response.status_code == 200 and response.headers["content-type"] == media_type


@pytest.mark.usefixtures("configured")
def test_api_documentation_needs_a_login(session: Session) -> None:
    anonymous = client_for()
    assert anonymous.get("/docs", follow_redirects=False).status_code == 303
    assert anonymous.get("/openapi.json", follow_redirects=False).status_code == 303
    assert anonymous.get("/redoc").status_code == 404
    client = client_for(session)
    log_in(client)
    assert "/api/workouts" in client.get("/openapi.json").json()["paths"]
    assert "swagger" in client.get("/docs").text.lower()


@pytest.mark.usefixtures("configured")
def test_pages_may_not_be_shown_in_a_frame_of_another_site() -> None:
    response = client_for().get("/login")
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["x-content-type-options"] == "nosniff"
    # Not 'same-origin': OpenStreetMap refuses tile requests without a Referer (403).
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
