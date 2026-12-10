"""HTTP client for the Sports Tracker API: authentication, rate limiting and retries.

Authentication is the session key from the browser, sent in the STTAuthorization header
(docs/api-notes.md). The key is never logged and never part of an error message.
"""

import logging
import time
from collections.abc import Callable
from typing import Any

import httpx

from move import __version__
from move.sportstracker.errors import ApiError, AuthenticationError, NotFoundError
from move.sportstracker.rate_limit import RateLimiter

BASE_URL = "https://api.sports-tracker.com/apiserver/v1"
AUTH_HEADER = "STTAuthorization"
USER_AGENT = f"Move/{__version__} (personal workout import)"
REQUEST_TIMEOUT_S = 60.0
MAX_ATTEMPTS = 5
FIRST_BACKOFF_S = 2.0
RETRY_STATUS_CODES = frozenset({429, 500, 502, 503, 504})
MAX_RETRY_AFTER_S = 300.0  # a longer Retry-After ends the attempts instead of blocking the worker
AUTH_FAILURE_STATUS_CODES = frozenset({401, 403})
ALL_WORKOUTS = 1_000_000

logger = logging.getLogger(__name__)


def backoff_s(attempt: int) -> float:
    """Wait before retry number `attempt` (1, 2, ...): 2, 4, 8, 16 s."""
    return FIRST_BACKOFF_S * 2 ** (attempt - 1)


def retry_after_s(response: httpx.Response | None) -> float | None:
    """Seconds the server asks to wait (Retry-After in seconds, RFC 9110 10.2.3), or None."""
    value = response.headers.get("Retry-After", "") if response is not None else ""
    return float(value) if value.strip().isdecimal() else None


def wait_before_retry_s(attempt: int, response: httpx.Response | None) -> float | None:
    """The backoff, or the server's longer Retry-After; None when that is too long to wait."""
    asked_s = retry_after_s(response)
    if asked_s is not None and asked_s > MAX_RETRY_AFTER_S:
        return None
    return max(backoff_s(attempt), asked_s or 0.0)


def raise_for_status(response: httpx.Response, path: str) -> None:
    """Turn an error status into the matching client error."""
    status = response.status_code
    if status in AUTH_FAILURE_STATUS_CODES:
        raise AuthenticationError(f"Session key rejected (HTTP {status})")
    if status == httpx.codes.NOT_FOUND:
        raise NotFoundError(f"Not found: {path}")
    if status >= httpx.codes.BAD_REQUEST:
        raise ApiError(f"HTTP {status} for {path}")


def payload_of(response: httpx.Response) -> Any:
    """Return the 'payload' of the JSON envelope, or raise when the envelope holds an error."""
    try:
        envelope = response.json()
    except ValueError as error:
        raise ApiError("The answer is not valid JSON") from error
    if envelope.get("error"):
        raise ApiError(f"Sports Tracker reports an error: {envelope['error']}")
    return envelope.get("payload")


class SportsTrackerClient:
    """Talks to Sports Tracker on behalf of one account. Use it as a context manager."""

    def __init__(
        self,
        session_key: str,
        requests_per_second: float = 1.0,
        sleep: Callable[[float], None] = time.sleep,
        rate_limiter: RateLimiter | None = None,
    ) -> None:
        self._headers = {AUTH_HEADER: session_key}
        self._rate_limiter = rate_limiter or RateLimiter(requests_per_second, sleep=sleep)
        self._sleep = sleep
        self._http = httpx.Client(
            base_url=BASE_URL, timeout=REQUEST_TIMEOUT_S, headers={"User-Agent": USER_AGENT}
        )

    def __enter__(self) -> "SportsTrackerClient":
        return self

    def __exit__(self, *exception: object) -> None:
        self._http.close()

    def list_workouts(self, limit: int = ALL_WORKOUTS) -> list[dict]:
        """Return the summaries of the account's workouts, newest first (one request)."""
        response = self._get("/workouts", {"limited": "true", "limit": limit})
        workouts = payload_of(response)
        if not isinstance(workouts, list):
            raise ApiError("The workout list has an unexpected format")
        return workouts

    def check_connection(self) -> None:
        """Ask for one workout; raises AuthenticationError when the key is not accepted."""
        self.list_workouts(limit=1)

    def download_fit(self, workout_key: str) -> bytes:
        """Return the FIT file of a workout, unchanged."""
        return self._get(f"/workout/exportFit/{workout_key}").content

    def _get(self, path: str, params: dict | None = None) -> httpx.Response:
        """GET with rate limiting; retry on 429, 5xx and network errors (5 attempts at most)."""
        response = None
        for attempt in range(MAX_ATTEMPTS):
            if attempt:
                wait_s = wait_before_retry_s(attempt, response)
                if wait_s is None:
                    raise ApiError(f"Sports Tracker asks to wait too long: {path}")
                self._sleep(wait_s)
            response = self._send_once(path, params)
            if response is not None and response.status_code not in RETRY_STATUS_CODES:
                raise_for_status(response, path)
                return response
        raise ApiError(f"No usable answer after {MAX_ATTEMPTS} attempts: {path}")

    def _send_once(self, path: str, params: dict | None) -> httpx.Response | None:
        """Send one request; return None when a network error makes a retry worthwhile."""
        self._rate_limiter.wait()
        try:
            return self._http.get(path, params=params, headers=self._headers)
        except httpx.TransportError as error:
            logger.warning("Request to %s failed (%s)", path, type(error).__name__)
            return None
