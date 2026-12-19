"""Too many login attempts from one address, or for one username, block them for a while."""

import pytest

from move.web.login_throttle import (
    MAX_ATTEMPTS_PER_ADDRESS,
    MAX_ATTEMPTS_PER_USERNAME,
    WINDOW_S,
    LoginThrottle,
)
from tests.web_helpers import client_for, log_in


class FakeClock:
    """A clock the test moves forward by hand."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_an_address_is_blocked_after_ten_attempts_until_the_window_passes() -> None:
    clock = FakeClock()
    throttle = LoginThrottle(clock)
    for attempt in range(MAX_ATTEMPTS_PER_ADDRESS):
        assert throttle.reserve("10.0.0.1", f"name-{attempt}")
    assert not throttle.reserve("10.0.0.1", "another-name")
    assert throttle.reserve("10.0.0.2", "another-name")
    clock.now += WINDOW_S
    assert throttle.reserve("10.0.0.1", "another-name")


def test_a_username_is_blocked_after_five_attempts_from_any_address() -> None:
    throttle = LoginThrottle(FakeClock())
    for attempt in range(MAX_ATTEMPTS_PER_USERNAME):
        assert throttle.reserve(f"10.0.0.{attempt}", "Jan")
    assert not throttle.reserve("10.0.0.99", " jan ")  # the same name
    assert throttle.reserve("10.0.0.99", "piet")


def test_a_refused_attempt_is_not_counted() -> None:
    throttle = LoginThrottle(FakeClock())
    for _ in range(MAX_ATTEMPTS_PER_USERNAME + 3):
        throttle.reserve("10.0.0.1", "jan")
    assert len(throttle.by_address.recent("10.0.0.1")) == MAX_ATTEMPTS_PER_USERNAME


def test_a_successful_login_clears_the_counts() -> None:
    throttle = LoginThrottle()
    throttle.reserve("10.0.0.1", "jan")
    throttle.forget("10.0.0.1", "Jan")
    assert not throttle.by_address.attempts and not throttle.by_username.attempts


def test_names_without_recent_attempts_are_swept_away() -> None:
    clock = FakeClock()
    throttle = LoginThrottle(clock)
    throttle.reserve("10.0.0.1", "random-name")
    clock.now += WINDOW_S
    throttle.reserve("10.0.0.2", "jan")
    assert list(throttle.by_username.attempts) == ["jan"]


@pytest.mark.usefixtures("configured")
def test_the_login_form_refuses_a_blocked_address() -> None:
    client = client_for()
    for attempt in range(MAX_ATTEMPTS_PER_ADDRESS):
        response = log_in(client, password="wrong", username=f"name-{attempt}")
        assert response.status_code == 200
    response = log_in(client)  # even the right password is refused for now
    assert response.status_code == 429 and "Te veel mislukte pogingen" in response.text


@pytest.mark.usefixtures("configured")
def test_the_login_form_refuses_a_blocked_username() -> None:
    client = client_for()
    for _ in range(MAX_ATTEMPTS_PER_USERNAME):
        assert log_in(client, password="wrong").status_code == 200
    assert log_in(client).status_code == 429
