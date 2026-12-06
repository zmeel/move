"""Log in and out of Move."""

import logging
import time
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from move.web.auth import missing_settings, safe_next_path, verify_csrf
from move.web.dependencies import DatabaseSession
from move.web.login import authenticate, start_session
from move.web.templating import templates

FAILED_LOGIN_DELAY_S = 1.0  # slows down guessing
HTTP_SEE_OTHER = 303

router = APIRouter()
logger = logging.getLogger(__name__)


def login_page(request: Request, next_path: str, error: str | None = None) -> HTMLResponse:
    """Render the login form, with the settings that are still missing."""
    context = {"next_path": next_path, "error": error, "missing_settings": missing_settings()}
    return templates.TemplateResponse(request, "login.html", context)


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
    """Check the credentials; on success start a fresh session."""
    identity = authenticate(session, username, password)
    if identity is None:
        logger.warning("Failed login attempt")
        time.sleep(FAILED_LOGIN_DELAY_S)
        return login_page(request, safe_next_path(next_path), "Onjuiste naam of wachtwoord.")
    start_session(request.session, identity)
    return RedirectResponse(safe_next_path(next_path), status_code=HTTP_SEE_OTHER)


@router.post("/logout", dependencies=[Depends(verify_csrf)])
def log_out(request: Request) -> RedirectResponse:
    """End the session."""
    request.session.clear()
    return RedirectResponse("/login", status_code=HTTP_SEE_OTHER)
