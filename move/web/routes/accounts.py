"""Accounts screen: list, add, change and delete Sports Tracker accounts."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from move.db.queries.accounts import (
    account_overviews,
    create_account,
    delete_account,
    display_name_taken,
    update_account,
)
from move.db.queries.sync_runs import queue_sync
from move.security.encryption import EncryptionKeyError
from move.web.account_page import render_account_page
from move.web.auth import flash, missing_settings, require_admin, verify_csrf
from move.web.dependencies import DatabaseSession, ExistingAccount, FormFields
from move.web.forms import FormResult, parse_account_form
from move.web.templating import templates

HTTP_SEE_OTHER = 303
HTTP_UNPROCESSABLE = 422
NO_ENCRYPTION_KEY = (
    "MOVE_ENCRYPTION_KEY ontbreekt of is ongeldig: sleutels kunnen niet veilig worden opgeslagen."
)

router = APIRouter(prefix="/accounts", dependencies=[Depends(require_admin)])
form_router = APIRouter(
    prefix="/accounts", dependencies=[Depends(require_admin), Depends(verify_csrf)]
)


def redirect_to(path: str) -> RedirectResponse:
    """Redirect after a form, so a page reload does not submit it again."""
    return RedirectResponse(path, status_code=HTTP_SEE_OTHER)


def check_unique_name(session: DatabaseSession, result: FormResult, except_id: int | None) -> None:
    """Add an error when another account already uses the name."""
    name = result.values["display_name"]
    if "display_name" not in result.errors and display_name_taken(session, name, except_id):
        result.errors["display_name"] = "Er is al een account met deze naam."


@router.get("", response_class=HTMLResponse)
def list_accounts(request: Request, session: DatabaseSession) -> HTMLResponse:
    """Show all accounts with their synchronisation state."""
    context = {"overviews": account_overviews(session), "missing_settings": missing_settings()}
    return templates.TemplateResponse(request, "accounts.html", context)


@router.get("/new", response_class=HTMLResponse)
def new_account(request: Request) -> HTMLResponse:
    """Show the form for a new account."""
    context = {"result": FormResult(values={"is_active": True})}
    return templates.TemplateResponse(request, "account_new.html", context)


def save_new_account(request: Request, session: DatabaseSession, result: FormResult) -> Response:
    """Store the account and queue its first synchronisation."""
    values = result.values
    try:
        account = create_account(session, values["display_name"], values["session_key"])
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
def add_account(request: Request, session: DatabaseSession, form: FormFields) -> Response:
    """Check the form for a new account and save it."""
    result = parse_account_form(form, is_new=True)
    check_unique_name(session, result, None)
    if result.errors:
        return templates.TemplateResponse(
            request, "account_new.html", {"result": result}, status_code=HTTP_UNPROCESSABLE
        )
    return save_new_account(request, session, result)


@router.get("/{account_id}", response_class=HTMLResponse)
def show_account(request: Request, session: DatabaseSession, account: ExistingAccount) -> Response:
    """Show one account: settings, profile, actions and synchronisation history."""
    return render_account_page(request, session, account)


@form_router.post("/{account_id}", response_model=None)
def change_account(
    request: Request, session: DatabaseSession, account: ExistingAccount, form: FormFields
) -> Response:
    """Save a changed name, active state or new session key."""
    result = parse_account_form(form, is_new=False)
    check_unique_name(session, result, account.id)
    if result.errors:
        return render_account_page(request, session, account, account_form=result)
    values = result.values
    try:
        update_account(
            session, account, values["display_name"], values["is_active"], values["session_key"]
        )
    except EncryptionKeyError:
        flash(request, NO_ENCRYPTION_KEY, "error")
        return redirect_to(f"/accounts/{account.id}")
    session.commit()
    flash(request, "Wijzigingen opgeslagen.", "success")
    return redirect_to(f"/accounts/{account.id}")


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
