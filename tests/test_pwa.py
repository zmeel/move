"""Move as a web app on a phone: manifest, service worker and offline page, without login."""

import pytest
from sqlalchemy.orm import Session

from move.web.templating import STATIC_DIR
from tests.web_helpers import client_for, log_in

pytestmark = pytest.mark.usefixtures("configured")


def test_the_service_worker_controls_every_page_and_is_never_stale() -> None:
    response = client_for().get("/sw.js")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/javascript")
    assert response.headers["cache-control"] == "no-cache"
    assert 'const PLAN_CACHE = "move-plans"' in response.text


def test_the_manifest_opens_move_full_screen_with_existing_icons() -> None:
    client = client_for()
    manifest = client.get("/manifest.webmanifest")
    assert manifest.headers["content-type"] == "application/manifest+json"
    content = manifest.json()
    assert (content["display"], content["start_url"], content["scope"]) == ("standalone", "/", "/")
    for icon in content["icons"]:
        path = icon["src"].removeprefix("/static/").split("?")[0]
        assert (STATIC_DIR / path).is_file()
        assert client.get(icon["src"]).status_code == 200


def test_the_offline_page_needs_no_login_and_reads_the_kept_plans() -> None:
    response = client_for().get("/offline", follow_redirects=False)
    assert response.status_code == 200
    assert "Geen verbinding" in response.text and "/static/js/offline.js" in response.text
    script = client_for().get("/static/js/offline.js", follow_redirects=False)
    assert script.status_code == 200 and "move.offline.plans" in script.text


def test_every_page_links_the_manifest_and_starts_the_service_worker() -> None:
    page = client_for().get("/login").text
    assert '<link rel="manifest" href="/manifest.webmanifest">' in page
    assert "/static/js/pwa.js?v=" in page


@pytest.mark.integration
def test_pages_say_whose_kept_data_they_may_show(session: Session) -> None:
    client = client_for(session)
    assert "data-user=" not in client.get("/login").text
    log_in(client)
    assert 'data-user="admin"' in client.get("/accounts/new").text


def test_browsers_find_the_icon_at_favicon_ico_without_login() -> None:
    response = client_for().get("/favicon.ico", follow_redirects=False)
    assert response.status_code == 200 and response.headers["content-type"] == "image/png"
    assert response.content.startswith(b"\x89PNG")
