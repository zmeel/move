"""The browser only runs Move's own script files, and stays on https once it got there."""

import re

import pytest

from move.config import get_settings
from move.web.templating import WEB_DIR
from tests.web_helpers import client_for, log_in

INLINE_HANDLER = re.compile(r"\son[a-z]+\s*=", re.IGNORECASE)
INLINE_SCRIPT = re.compile(r"<script(?![^>]*\bsrc=)[^>]*>", re.IGNORECASE)
JAVASCRIPT_URL = re.compile(r"javascript:", re.IGNORECASE)
TEMPLATES = sorted((WEB_DIR / "templates").glob("*.html"))


def policy_of(response) -> dict[str, str]:
    """The directives of the content security policy, by name."""
    directives = (
        part.strip().split(" ", 1)
        for part in response.headers["content-security-policy"].split(";")
    )
    return {name: values for name, values in directives}


@pytest.mark.usefixtures("configured")
def test_pages_only_run_scripts_from_move_itself() -> None:
    policy = policy_of(client_for().get("/login"))
    assert policy["script-src"] == "'self'"
    assert policy["frame-ancestors"] == "'none'" and policy["object-src"] == "'none'"
    assert "https://tile.openstreetmap.org" in policy["img-src"]


@pytest.mark.parametrize("template", TEMPLATES, ids=lambda path: path.name)
def test_templates_have_no_inline_script(template) -> None:
    text = template.read_text()
    assert not INLINE_HANDLER.search(text), "use data-confirm or data-auto-submit (form_actions.js)"
    assert not INLINE_SCRIPT.search(text) and not JAVASCRIPT_URL.search(text)


@pytest.mark.usefixtures("configured")
def test_hsts_only_when_move_is_reached_over_https_only(monkeypatch) -> None:
    assert "strict-transport-security" not in client_for().get("/login").headers
    monkeypatch.setenv("MOVE_SECURE_COOKIES", "true")
    get_settings.cache_clear()
    response = client_for().get("/login")
    assert response.headers["strict-transport-security"] == "max-age=31536000"


@pytest.mark.integration
@pytest.mark.usefixtures("configured")
def test_the_api_documentation_may_load_swagger_from_its_cdn(session) -> None:
    client = client_for(session)
    log_in(client)
    policy = policy_of(client.get("/docs"))
    assert "https://cdn.jsdelivr.net" in policy["script-src"]
    assert policy["frame-ancestors"] == "'none'"
