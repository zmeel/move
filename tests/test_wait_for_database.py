"""The app waits for the database at start-up instead of crashing."""

import logging

import pytest
from sqlalchemy import Engine, create_engine

from move.db.wait import RETRY_INTERVAL_S, wait_for_database

UNREACHABLE_DATABASE = "postgresql+psycopg://nobody:secret@127.0.0.1:1/missing"


class FakeClock:
    """A clock that only moves when the code under test 'sleeps'."""

    def __init__(self) -> None:
        self.now_s = 0.0
        self.sleep_count = 0

    def time(self) -> float:
        return self.now_s

    def sleep(self, seconds: float) -> None:
        self.now_s += seconds
        self.sleep_count += 1


def unreachable_engine() -> Engine:
    return create_engine(UNREACHABLE_DATABASE, connect_args={"connect_timeout": 2})


def test_gives_up_after_the_timeout_and_retries_meanwhile() -> None:
    clock = FakeClock()
    reachable = wait_for_database(unreachable_engine(), 10, clock.time, clock.sleep)
    assert reachable is False
    assert clock.sleep_count == 10 // RETRY_INTERVAL_S


def test_logs_the_reason_without_the_password(caplog: pytest.LogCaptureFixture) -> None:
    clock = FakeClock()
    with caplog.at_level(logging.INFO, logger="move.db.wait"):
        wait_for_database(unreachable_engine(), 2, clock.time, clock.sleep)
    assert "127.0.0.1" in caplog.text
    assert "secret" not in caplog.text


@pytest.mark.integration
def test_returns_at_once_when_the_database_answers(engine: Engine) -> None:
    clock = FakeClock()
    assert wait_for_database(engine, 10, clock.time, clock.sleep) is True
    assert clock.sleep_count == 0
