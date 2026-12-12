"""Leaving a busy Overpass server alone: longer after each busy answer, as it asks."""

from move.osm.backoff import FIRST_WAIT_S, MAX_WAIT_S, BusyBackoff


def test_each_busy_answer_doubles_the_wait_up_to_an_hour() -> None:
    backoff = BusyBackoff()
    waits = [backoff.busy(0.0, None) for _ in range(7)]
    assert waits == [240.0, 480.0, 960.0, 1920.0, MAX_WAIT_S, MAX_WAIT_S, MAX_WAIT_S]
    assert not backoff.may_ask(MAX_WAIT_S - 1) and backoff.may_ask(MAX_WAIT_S)


def test_the_server_s_retry_after_is_respected_and_a_calm_run_starts_over() -> None:
    backoff = BusyBackoff()
    assert backoff.busy(100.0, 600.0) == 600.0
    assert not backoff.may_ask(699.0) and backoff.may_ask(700.0)
    backoff.calm()
    assert backoff.busy(700.0, None) == FIRST_WAIT_S
