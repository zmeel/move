"""Accounts screen: list, add, change and delete Sports Tracker accounts.

A user sees and manages only their own accounts; the admin manages all and chooses the owner.
"""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from move.db.queries.accounts import (
    account_overviews,
    create_account,
    delete_account,
    display_name_taken,
    set_account_owner,
    update_account,
)
from move.db.queries.sync_runs import queue_sync
from move.db.queries.users import account_owner_choices, user_choices
from move.security.encryption import EncryptionKeyError
from move.web.account_page import AccountForms, owner_choices, render_account_page
from move.web.auth import flash, missing_settings, verify_csrf
from move.web.dependencies import DatabaseSession, ExistingAccount, FormFields
from move.web.forms import FormResult, parse_account_form, parse_owner
from move.web.templating import templates
from move.web.viewer import CurrentViewer, Viewer, current_viewer, managed_account_ids

HTTP_SEE_OTHER = 303
HTTP_UNPROCESSABLE = 422
NO_ENCRYPTION_KEY = (
    "MOVE_ENCRYPTION_KEY ontbreekt of is ongeldig: sleutels kunnen niet veilig worden opgeslagen."
)

router = APIRouter(prefix="/accounts", dependencies=[Depends(current_viewer)])
form_router = APIRouter(
    prefix="/accounts", dependencies=[Depends(current_viewer), Depends(verify_csrf)]
)


def redirect_to(path: str) -> RedirectResponse:
    """Redirect after a form, so a page reload does not submit it again."""
    return RedirectResponse(path, status_code=HTTP_SEE_OTHER)


def check_unique_name(session: DatabaseSession, result: FormResult, except_id: int | None) -> None:
    """Add an error when another account already uses the name."""
    name = result.values["display_name"]
    if "display_name" not in result.errors and display_name_taken(session, name, except_id):
        result.errors["display_name"] = "Er is al een account met deze naam."


def check_owner(
    session: DatabaseSession, viewer: Viewer, form: FormFields, result: FormResult
) -> None:
    """Who the account belongs to: the admin chooses, a user's accounts are always their own."""
    if not viewer.is_admin:
        result.values["user_id"] = viewer.user_id
        return
    owner_ids = {user_id for user_id, _ in account_owner_choices(session)}
    result.values["user_id"], error = parse_owner(form, owner_ids)
    if error:
        result.errors["owner"] = error


@router.get("", response_class=HTMLResponse)
def list_accounts(
    request: Request, session: DatabaseSession, viewer: CurrentViewer
) -> HTMLResponse:
    """Show the accounts the viewer manages, with their synchronisation state."""
    context = {
        "overviews": account_overviews(session, managed_account_ids(session, viewer)),
        "owner_names": dict(user_choices(session)) if viewer.is_admin else None,
        "missing_settings": missing_settings(),
    }
    return templates.TemplateResponse(request, "accounts.html", context)


def new_account_page(
    request: Request, session: DatabaseSession, result: FormResult, status_code: int = 200
) -> HTMLResponse:
    """The form for a new account; the admin also chooses whose account it is."""
    context = {"result": result, "owners": owner_choices(request, session)}
    return templates.TemplateResponse(request, "account_new.html", context, status_code=status_code)


@router.get("/new", response_class=HTMLResponse)
def new_account(request: Request, session: DatabaseSession) -> HTMLResponse:
    """Show the form for a new account."""
    return new_account_page(request, session, FormResult(values={"is_active": True}))


def save_new_account(request: Request, session: DatabaseSession, result: FormResult) -> Response:
    """Store the account and queue its first synchronisation."""
    values = result.values
    try:
        account = create_account(
            session, values["display_name"], values["session_key"], values["user_id"]
        )
    except EncryptionKeyError:
        flash(request, NO_ENCRYPTION_KEY, "error")
        return redirect_to("/accounts")
    queue_sync(session, account.id)
    session.commit()
    flash(
        request, "Account toegevoegd. De worker begint binnen een minuut met importeren.", "success"
    )
    return redirect_to(f"/accounts/{account.id}")


@form_router.post("", response_model=None)
def add_account(
    request: Request, session: DatabaseSession, viewer: CurrentViewer, form: FormFields
) -> Response:
    """Check the form for a new account and save it."""
    result = parse_account_form(form, is_new=True)
    check_unique_name(session, result, None)
    check_owner(session, viewer, form, result)
    if result.errors:
        return new_account_page(request, session, result, HTTP_UNPROCESSABLE)
    return save_new_account(request, session, result)


@router.get("/{account_id}", response_class=HTMLResponse)
def show_account(request: Request, session: DatabaseSession, account: ExistingAccount) -> Response:
    """Show one account: settings, profile, actions and synchronisation history."""
    return render_account_page(request, session, account)


def save_account_changes(
    request: Request, session: DatabaseSession, account: ExistingAccount, values: dict
) -> Response:
    """Store the checked changes; a new session key is encrypted."""
    try:
        update_account(
            session, account, values["display_name"], values["is_active"], values["session_key"]
        )
    except EncryptionKeyError:
        flash(request, NO_ENCRYPTION_KEY, "error")
        return redirect_to(f"/accounts/{account.id}")
    set_account_owner(session, account, values["user_id"])
    session.commit()
    flash(request, "Wijzigingen opgeslagen.", "success")
    return redirect_to(f"/accounts/{account.id}")


@form_router.post("/{account_id}", response_model=None)
def change_account(
    request: Request,
    session: DatabaseSession,
    viewer: CurrentViewer,
    account: ExistingAccount,
    form: FormFields,
) -> Response:
    """Save a changed name, active state, new session key or (admin) owner."""
    result = parse_account_form(form, is_new=False)
    check_unique_name(session, result, account.id)
    check_owner(session, viewer, form, result)
    if result.errors:
        return render_account_page(request, session, account, AccountForms(account=result))
    return save_account_changes(request, session, account, result.values)


@form_router.post("/{account_id}/delete")
def remove_account(
    request: Request, session: DatabaseSession, account: ExistingAccount
) -> RedirectResponse:
    """Delete an account with all its workouts."""
    name = account.display_name
    delete_account(session, account)
    session.commit()
    flash(request, f"Account '{name}' en de workouts ervan zijn verwijderd.", "success")
    return redirect_to("/accounts")
