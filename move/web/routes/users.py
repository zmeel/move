"""Users on the settings page (admin only): add, who may see everything, reset, delete."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse, Response

from move.config import get_settings
from move.db.queries.users import (
    create_user,
    delete_user,
    find_user,
    get_user,
    list_users,
    set_password,
    set_users_who_see_all,
)
from move.web.auth import flash, verify_csrf
from move.web.dependencies import DatabaseSession, FormFields
from move.web.routes.settings import render_settings
from move.web.user_forms import parse_new_user, password_error, users_who_see_all
from move.web.viewer import require_admin

HTTP_SEE_OTHER = 303

router = APIRouter(
    prefix="/settings/users", dependencies=[Depends(require_admin), Depends(verify_csrf)]
)


def back_to_users(request: Request, message: str, kind: str = "success") -> RedirectResponse:
    """Show a message and return to the users on the settings page."""
    flash(request, message, kind)
    return RedirectResponse("/settings#users", status_code=HTTP_SEE_OTHER)


@router.post("", response_model=None)
def add_user(request: Request, session: DatabaseSession, form: FormFields) -> Response:
    """Create a user with a temporary password."""
    result = parse_new_user(form, get_settings().admin_username)
    if "username" not in result.errors and find_user(session, result.values["username"]):
        result.errors["username"] = "Deze gebruiker bestaat al."
    if result.errors:
        return render_settings(request, session, user_form=result)
    create_user(session, result.values["username"], result.values["password"])
    session.commit()
    username = result.values["username"]
    message = f"Gebruiker '{username}' aangemaakt. Geef het tijdelijke wachtwoord door."
    return back_to_users(request, message)


@router.post("/access")
def save_access(request: Request, session: DatabaseSession, form: FormFields) -> Response:
    """Store which users may see the workouts of all accounts."""
    set_users_who_see_all(session, users_who_see_all(form))
    session.commit()
    return back_to_users(request, "Wie alles mag zien is opgeslagen.")


@router.post("/{user_id}/password", response_model=None)
def reset_password(
    request: Request, session: DatabaseSession, form: FormFields, user_id: int
) -> Response:
    """Give a user a new temporary password, for example when they forgot theirs."""
    user = get_user(session, user_id)
    error = password_error(form.get("password", ""))
    if user is None or error:
        return back_to_users(request, error or "Deze gebruiker bestaat niet.", "error")
    set_password(session, user, form["password"], must_change=True)
    session.commit()
    return back_to_users(request, f"Tijdelijk wachtwoord voor '{user.username}' ingesteld.")


@router.post("/{user_id}/delete")
def remove_user(request: Request, session: DatabaseSession, user_id: int) -> Response:
    """Delete a user who has no Sports Tracker accounts left."""
    overview = next((item for item in list_users(session) if item.user.id == user_id), None)
    if overview is None:
        return back_to_users(request, "Deze gebruiker bestaat niet.", "error")
    if overview.account_count:
        message = "Deze gebruiker heeft nog accounts. Verwijder ze of geef ze een andere eigenaar."
        return back_to_users(request, message, "error")
    delete_user(session, overview.user)
    session.commit()
    return back_to_users(request, f"Gebruiker '{overview.user.username}' verwijderd.")
