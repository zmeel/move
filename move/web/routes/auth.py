"""Log in and out of Move."""

import asyncio
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from move.web.auth import missing_settings, safe_next_path, verify_csrf
from move.web.dependencies import DatabaseSession
from move.web.login import authenticate, start_session
from move.web.login_log import LoginOutcome, login_log_line, send_login_line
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


async def failed_login(request: Request, session: DatabaseSession, next_path: str) -> HTMLResponse:
    """Wait a second (the attempt stays counted), holding no database connection or thread."""
    logger.warning("Failed login attempt")
    if FAILED_LOGIN_DELAY_S > 0:
        await run_in_threadpool(session.close)  # returns the connection to the pool
        await asyncio.sleep(FAILED_LOGIN_DELAY_S)
    return login_page(request, safe_next_path(next_path), WRONG_LOGIN_MESSAGE)


def with_login_log[ResponseType: Response](
    response: ResponseType, outcome: LoginOutcome, username: str, address: str
) -> ResponseType:
    """Send the attempt to Notities after the response, so logging in never waits for it."""
    response.background = BackgroundTask(
        send_login_line, login_log_line(outcome, username, address)
    )
    return response


def blocked_login(request: Request, next_path: str) -> HTMLResponse:
    """Refuse the login without checking it: too many attempts from this address or name."""
    logger.warning("Login refused: too many failed attempts from this address or for this name")
    return login_page(request, safe_next_path(next_path), BLOCKED_MESSAGE, HTTP_TOO_MANY_REQUESTS)


@router.get("/login", response_class=HTMLResponse)
def show_login(
    request: Request, next_path: Annotated[str, Query(alias="next")] = "/"
) -> HTMLResponse:
    """Show the login form; `next` is the page to return to afterwards."""
    return login_page(request, safe_next_path(next_path))


@router.post("/login", dependencies=[Depends(verify_csrf)], response_model=None)
async def log_in(
    request: Request,
    session: DatabaseSession,
    username: Annotated[str, Form()],
    password: Annotated[str, Form()],
    next_path: Annotated[str, Form()] = "/",
) -> HTMLResponse | RedirectResponse:
    """Check the credentials; on success start a fresh session. Every attempt goes to Notities."""
    address = client_address(request)
    if not login_throttle.reserve(address, username):
        blocked = blocked_login(request, next_path)
        return with_login_log(blocked, LoginOutcome.BLOCKED, username, address)
    identity = await run_in_threadpool(authenticate, session, username, password)
    if identity is None:
        failed = await failed_login(request, session, next_path)
        return with_login_log(failed, LoginOutcome.FAILED, username, address)
    login_throttle.forget(address, username)
    start_session(request.session, identity)
    response = RedirectResponse(safe_next_path(next_path), status_code=HTTP_SEE_OTHER)
    return with_login_log(response, LoginOutcome.SUCCEEDED, username, address)


@router.post("/logout", dependencies=[Depends(verify_csrf)])
def log_out(request: Request) -> RedirectResponse:
    """End the session."""
    request.session.clear()
    return RedirectResponse("/login", status_code=HTTP_SEE_OTHER)
