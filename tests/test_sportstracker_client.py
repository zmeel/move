"""Sports Tracker client: all HTTP is mocked with respx, nothing goes to the real API."""

import httpx
import pytest
import respx

from move.importer.runner import build_client
from move.sportstracker.client import BASE_URL, MAX_ATTEMPTS, SportsTrackerClient
from move.sportstracker.errors import ApiError, AuthenticationError, NotFoundError
from move.sportstracker.rate_limit import RateLimiter, shared_rate_limiter

SESSION_KEY = "test-session-key"
WORKOUTS_URL = f"{BASE_URL}/workouts"
FIT_URL = f"{BASE_URL}/workout/exportFit/abc123"


@pytest.fixture
def sleeps() -> list[float]:
    """Collects the waits of the client instead of really sleeping."""
    return []


@pytest.fixture
def client(sleeps: list[float]) -> SportsTrackerClient:
    """A client that does not really sleep."""
    return SportsTrackerClient(SESSION_KEY, requests_per_second=1.0, sleep=sleeps.append)


@respx.mock
def test_workout_list_is_read_from_the_payload_with_the_session_key_header(client) -> None:
    route = respx.get(WORKOUTS_URL).respond(json={"error": None, "payload": [{"a": 1}]})
    assert client.list_workouts() == [{"a": 1}]
    request = route.calls.last.request
    assert request.headers["STTAuthorization"] == SESSION_KEY
    assert request.url.params["limited"] == "true"


@respx.mock
def test_fit_file_is_returned_unchanged(client) -> None:
    respx.get(FIT_URL).respond(content=b"\x0e\x10FIT-bytes")
    assert client.download_fit("abc123") == b"\x0e\x10FIT-bytes"


@respx.mock
def test_rate_limit_and_server_errors_are_retried_with_backoff(client, sleeps) -> None:
    responses = [httpx.Response(429), httpx.Response(502), httpx.Response(200, content=b"ok")]
    route = respx.get(FIT_URL).mock(side_effect=responses)
    assert client.download_fit("abc123") == b"ok"
    assert route.call_count == 3
    assert 2.0 in sleeps and 4.0 in sleeps


@respx.mock
def test_network_errors_are_retried(client) -> None:
    side_effect = [httpx.ConnectTimeout("slow"), httpx.Response(200, content=b"ok")]
    respx.get(FIT_URL).mock(side_effect=side_effect)
    assert client.download_fit("abc123") == b"ok"


@respx.mock
def test_client_gives_up_after_five_attempts(client) -> None:
    route = respx.get(FIT_URL).respond(503)
    with pytest.raises(ApiError, match="5 attempts"):
        client.download_fit("abc123")
    assert route.call_count == MAX_ATTEMPTS


@respx.mock
def test_rejected_key_raises_authentication_error_without_the_key(client) -> None:
    respx.get(WORKOUTS_URL).respond(403, json={"error": {"description": "Forbidden"}})
    with pytest.raises(AuthenticationError) as raised:
        client.check_connection()
    assert SESSION_KEY not in str(raised.value)


@respx.mock
def test_missing_file_and_error_envelope_raise_their_own_errors(client) -> None:
    respx.get(FIT_URL).respond(404)
    respx.get(WORKOUTS_URL).respond(json={"error": {"code": "x"}, "payload": None})
    with pytest.raises(NotFoundError):
        client.download_fit("abc123")
    with pytest.raises(ApiError, match="reports an error"):
        client.list_workouts()


def test_rate_limiter_waits_the_rest_of_the_interval() -> None:
    now = [100.0]
    sleeps: list[float] = []
    limiter = RateLimiter(2.0, clock=lambda: now[0], sleep=sleeps.append)
    limiter.wait()  # first request: no wait
    now[0] += 0.2
    limiter.wait()  # 0.5 s interval, 0.2 s passed: wait 0.3 s
    now[0] += 1.0
    limiter.wait()  # enough time passed: no wait
    assert sleeps == [pytest.approx(0.3)]


@respx.mock
def test_a_longer_retry_after_of_the_server_is_respected(client, sleeps) -> None:
    responses = [httpx.Response(429, headers={"Retry-After": "30"}), httpx.Response(200)]
    respx.get(FIT_URL).mock(side_effect=responses)
    client.download_fit("abc123")
    assert 30.0 in sleeps  # instead of the 2 s backoff


@respx.mock
def test_a_retry_after_beyond_five_minutes_stops_the_attempts(client, sleeps) -> None:
    respx.get(FIT_URL).mock(return_value=httpx.Response(503, headers={"Retry-After": "3600"}))
    with pytest.raises(ApiError, match="wait too long"):
        client.download_fit("abc123")
    assert sleeps == []


def test_every_client_of_the_process_shares_one_limiter() -> None:
    first, second = build_client("key-a"), build_client("key-b")
    assert first._rate_limiter is second._rate_limiter
    assert shared_rate_limiter(1.0) is shared_rate_limiter(1.0)
