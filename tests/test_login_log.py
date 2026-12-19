"""Every login attempt goes to Notities as one line, without ever blocking a login."""

import json
from collections.abc import Iterator

import httpx
import pytest
import respx

from move.config import get_settings
from move.web.login_log import LoginOutcome, login_log_line, send_login_line
from move.web.login_throttle import LoginThrottle
from tests.web_helpers import client_for, log_in

NOTITIES_URL = "http://notities.test:8080"
LOG_URL = f"{NOTITIES_URL}/api/log"
TEST_TOKEN = "test-token-for-notities-api"


@pytest.fixture
def notities(monkeypatch: pytest.MonkeyPatch, configured: None) -> Iterator[respx.Route]:
    """Move configured to log in Notities, with Notities mocked."""
    monkeypatch.setenv("MOVE_NOTITIES_URL", NOTITIES_URL + "/")
    monkeypatch.setenv("MOVE_NOTITIES_API_TOKEN", TEST_TOKEN)
    get_settings.cache_clear()
    with respx.mock(assert_all_called=False) as mock:
        yield mock.post(LOG_URL).mock(return_value=httpx.Response(200, json={"note": 1}))
    get_settings.cache_clear()


def sent_line(route: respx.Route, call: int = -1) -> str:
    """The text of a line that was sent to Notities."""
    request = route.calls[call].request
    assert request.headers["Authorization"] == f"Bearer {TEST_TOKEN}"
    body = json.loads(request.content)
    assert body["note"] == "Inlogpogingen Move"
    return body["text"]


def test_successful_and_failed_logins_are_sent(notities: respx.Route) -> None:
    client = client_for()
    assert log_in(client, password="wrong").status_code == 200
    assert log_in(client).status_code == 303
    assert sent_line(notities, 0) == "Move · mislukt · admin · testclient"
    assert sent_line(notities, 1) == "Move · gelukt · admin · testclient"


def test_blocked_login_is_sent(notities: respx.Route, monkeypatch: pytest.MonkeyPatch) -> None:
    throttle = LoginThrottle()
    monkeypatch.setattr(throttle, "reserve", lambda _address, _username: False)
    monkeypatch.setattr("move.web.routes.auth.login_throttle", throttle)
    assert log_in(client_for()).status_code == 429
    assert (
        sent_line(notities) == "Move · geweigerd (te veel mislukte pogingen) · admin · testclient"
    )


def test_unreachable_notities_does_not_stop_a_login(notities: respx.Route) -> None:
    notities.mock(side_effect=httpx.ConnectError("no route to host"))
    assert log_in(client_for()).status_code == 303


@pytest.mark.usefixtures("configured")
def test_nothing_is_sent_without_notities_settings() -> None:
    with respx.mock(assert_all_called=False) as mock:
        send_login_line("Move · gelukt · admin · 127.0.0.1")
    assert not mock.calls


def test_log_line_keeps_usernames_short_and_on_one_line() -> None:
    line = login_log_line(LoginOutcome.FAILED, "a\nb " + "x" * 80, "10.0.0.1")
    assert "\n" not in line and line.endswith("… · 10.0.0.1")
    assert (
        login_log_line(LoginOutcome.FAILED, "  ", "10.0.0.1")
        == "Move · mislukt · (leeg) · 10.0.0.1"
    )
