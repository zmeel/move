"""Send every login attempt to Notities, the user's notes app, as one line in a note.

Notities is optional: without MOVE_NOTITIES_URL and MOVE_NOTITIES_API_TOKEN nothing is sent.
Logging in never waits for Notities or fails because of it: the line is sent after the
response, and errors are only written to the log.
"""

import logging
from enum import StrEnum

import httpx

from move.config import get_settings

NOTITIES_LOG_PATH = "/api/log"
NOTITIES_TIMEOUT_S = 5.0
MAX_LOGGED_USERNAME_LENGTH = 50  # a long "username" is probably a pasted password or junk
EMPTY_USERNAME = "(leeg)"

logger = logging.getLogger(__name__)


class LoginOutcome(StrEnum):
    """How a login attempt ended, in the words of the log line."""

    SUCCEEDED = "gelukt"
    FAILED = "mislukt"
    BLOCKED = "geweigerd (te veel mislukte pogingen)"


def login_log_line(outcome: LoginOutcome, username: str, address: str) -> str:
    """One line for the log, such as 'Move · mislukt · jan · 192.168.1.20'."""
    name = " ".join(username.split()) or EMPTY_USERNAME
    if len(name) > MAX_LOGGED_USERNAME_LENGTH:
        name = name[: MAX_LOGGED_USERNAME_LENGTH - 1] + "…"
    return f"Move · {outcome} · {name} · {address}"


def send_login_line(line: str) -> None:
    """Post the line to Notities, if it is configured; a failure is logged, never raised."""
    settings = get_settings()
    if not settings.notities_url or settings.notities_api_token is None:
        return
    url = settings.notities_url.rstrip("/") + NOTITIES_LOG_PATH
    token = settings.notities_api_token.get_secret_value()
    payload = {"note": settings.notities_log_note, "text": line}
    try:
        response = httpx.post(
            url,
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
            timeout=NOTITIES_TIMEOUT_S,
        )
        response.raise_for_status()
    except httpx.HTTPError as error:
        logger.warning("Could not log the login attempt in Notities: %s", error)
