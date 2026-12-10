"""Log in and out of Move."""

import logging
import time
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from move.web.auth import missing_settings, safe_next_path, verify_csrf
from move.web.dependencies import DatabaseSession
from move.web.login import authenticate, start_session
from move.web.login_throttle import login_throttle
from move.web.templating import templates

FAILED_LOGIN_DELAY_S = 1.0  # slows down guessing
HTTP_SEE_OTHER = 303
HTTP_TOO_MANY_REQUESTS = 429
UNKNOWN_ADDRESS = "unknown"
WRONG_LOGIN_MESSAGE = "Onjuiste naam of wachtwoord."
BLOCKED_MESSAGE = "Te veel mislukte pogingen. Probeer het over een kwartier opnieuw."

router = APIRouter()
logger = logging.getLogger(__name__)


def login_page(
    request: Request, next_path: str, error: str | None = None, status_code: int = 200
) -> HTMLResponse:
    """Render the login form, with the settings that are still missing."""
    context = {"next_path": next_path, "error": error, "missing_settings": missing_settings()}
    return templates.TemplateResponse(request, "login.html", context, status_code=status_code)


def client_address(request: Request) -> str:
    """The address the login comes from, for the throttle."""
    return request.client.host if request.client else UNKNOWN_ADDRESS


def failed_login(request: Request, session: DatabaseSession, next_path: str) -> HTMLResponse:
    """Count the failure and wait a second, without holding a database connection meanwhile."""
    logger.warning("Failed login attempt")
    login_throttle.record_failure(client_address(request))
    if FAILED_LOGIN_DELAY_S > 0:
        session.close()  # returns the connection to the pool before the wait
        time.sleep(FAILED_LOGIN_DELAY_S)
    return login_page(request, safe_next_path(next_path), WRONG_LOGIN_MESSAGE)


@router.get("/login", response_class=HTMLResponse)
def show_login(
    request: Request, next_path: Annotated[str, Query(alias="next")] = "/"
) -> HTMLResponse:
    """Show the login form; `next` is the page to return to afterwards."""
    return login_page(request, safe_next_path(next_path))


@router.post("/login", dependencies=[Depends(verify_csrf)], response_model=None)
def log_in(
    request: Request,
    session: DatabaseSession,
    username: Annotated[str, Form()],
    password: Annotated[str, Form()],
    next_path: Annotated[str, Form()] = "/",
) -> HTMLResponse | RedirectResponse:
    """Check the credentials; on success start a fresh session. Many failures: blocked a while."""
    if login_throttle.is_blocked(client_address(request)):
        logger.warning("Login refused: too many failed attempts from this address")
        next_path = safe_next_path(next_path)
        return login_page(request, next_path, BLOCKED_MESSAGE, HTTP_TOO_MANY_REQUESTS)
    identity = authenticate(session, username, password)
    if identity is None:
        return failed_login(request, session, next_path)
    login_throttle.forget(client_address(request))
    start_session(request.session, identity)
    return RedirectResponse(safe_next_path(next_path), status_code=HTTP_SEE_OTHER)


@router.post("/logout", dependencies=[Depends(verify_csrf)])
def log_out(request: Request) -> RedirectResponse:
    """End the session."""
    request.session.clear()
    return RedirectResponse("/login", status_code=HTTP_SEE_OTHER)
