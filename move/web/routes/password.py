"""Change your own password; a user with a temporary password lands here after logging in."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from move.db.queries.users import get_user, set_password
from move.security.passwords import verify_password
from move.web.auth import flash, verify_csrf
from move.web.dependencies import DatabaseSession, FormFields
from move.web.forms import FormResult
from move.web.templating import templates
from move.web.user_forms import MIN_PASSWORD_LENGTH, parse_password_change
from move.web.viewer import Viewer, logged_in_viewer

HTTP_SEE_OTHER = 303
HTTP_UNPROCESSABLE = 422
ADMIN_PASSWORD_MESSAGE = (
    "Het wachtwoord van de beheerder staat in .env (MOVE_ADMIN_PASSWORD_HASH); zie de README."
)

router = APIRouter(prefix="/password")
LoggedInViewer = Annotated[Viewer, Depends(logged_in_viewer)]


def password_page(
    request: Request, viewer: Viewer, result: FormResult | None = None
) -> HTMLResponse:
    """The form; with a result, the errors of the last attempt."""
    context = {
        "viewer": viewer,
        "result": result or FormResult(),
        "min_length": MIN_PASSWORD_LENGTH,
    }
    status = HTTP_UNPROCESSABLE if result and result.errors else 200
    return templates.TemplateResponse(request, "password.html", context, status_code=status)


def admin_elsewhere(request: Request) -> RedirectResponse:
    """The admin's password cannot be changed here."""
    flash(request, ADMIN_PASSWORD_MESSAGE, "info")
    return RedirectResponse("/", status_code=HTTP_SEE_OTHER)


@router.get("", response_class=HTMLResponse, response_model=None)
def show_password_form(request: Request, viewer: LoggedInViewer) -> Response:
    """Show the form to choose a new password."""
    return admin_elsewhere(request) if viewer.is_admin else password_page(request, viewer)


@router.post("", dependencies=[Depends(verify_csrf)], response_model=None)
def change_password(
    request: Request, session: DatabaseSession, viewer: LoggedInViewer, form: FormFields
) -> Response:
    """Check the current password and store the new one."""
    user = None if viewer.user_id is None else get_user(session, viewer.user_id)
    if user is None:
        return admin_elsewhere(request)
    result = parse_password_change(form)
    if not verify_password(result.values["current_password"], user.password_hash):
        result.errors["current_password"] = "Het huidige wachtwoord klopt niet."
    if result.errors:
        return password_page(request, viewer, result)
    set_password(session, user, result.values["new_password"], must_change=False)
    session.commit()
    request.session["session_version"] = user.session_version  # this session stays logged in
    flash(request, "Je nieuwe wachtwoord is opgeslagen.", "success")
    return RedirectResponse("/", status_code=HTTP_SEE_OTHER)
