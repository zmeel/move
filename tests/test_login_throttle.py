"""Too many failed logins from one address block it for a while."""

import pytest

from move.web.login_throttle import MAX_FAILURES, WINDOW_S, LoginThrottle
from tests.web_helpers import client_for, log_in


class FakeClock:
    """A clock the test moves forward by hand."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_an_address_is_blocked_after_ten_failures_until_the_window_passes() -> None:
    clock = FakeClock()
    throttle = LoginThrottle(clock)
    for _ in range(MAX_FAILURES - 1):
        throttle.record_failure("10.0.0.1")
    assert not throttle.is_blocked("10.0.0.1")
    throttle.record_failure("10.0.0.1")
    assert throttle.is_blocked("10.0.0.1") and not throttle.is_blocked("10.0.0.2")
    clock.now += WINDOW_S
    assert not throttle.is_blocked("10.0.0.1")


def test_a_successful_login_clears_the_count() -> None:
    throttle = LoginThrottle()
    throttle.record_failure("10.0.0.1")
    throttle.forget("10.0.0.1")
    assert len(throttle.recent_failures("10.0.0.1")) == 0


@pytest.mark.usefixtures("configured")
def test_the_login_form_refuses_a_blocked_address() -> None:
    client = client_for()
    for _ in range(MAX_FAILURES):
        assert log_in(client, password="wrong").status_code == 200
    response = log_in(client)  # even the right password is refused for now
    assert response.status_code == 429 and "Te veel mislukte pogingen" in response.text
