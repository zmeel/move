"""Actions on one account: test the connection, synchronise now, profiles and zones."""

from datetime import date

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse, Response

from move.db.models import Account
from move.db.queries.accounts import session_key_of, set_needs_new_key, set_zone_model
from move.db.queries.metrics import clear_metrics
from move.db.queries.profiles import delete_profile, save_profile
from move.db.queries.sync_runs import queue_sync
from move.importer.runner import build_client
from move.metrics.settings import zone_model_json
from move.security.encryption import EncryptionKeyError, SecretUnreadableError
from move.sportstracker.errors import AuthenticationError, SportsTrackerError
from move.web.account_page import AccountForms, render_account_page
from move.web.alpha1_suggestion import form_with_suggestion, suggest_alpha1_levels
from move.web.auth import flash, verify_csrf
from move.web.dependencies import DatabaseSession, ExistingAccount, FormFields
from move.web.forms import FormResult, parse_profile_form
from move.web.routes.workouts import display_zone
from move.web.settings_forms import parse_account_zone_form
from move.web.viewer import current_viewer

HTTP_SEE_OTHER = 303
ESTIMATE_ACTION = "estimate-alpha1"  # the value of the estimate button in the profile form
ZONES_SAVED_MESSAGE = (
    "Hartslagzones opgeslagen. De worker rekent de workouts van dit account binnen enkele "
    "minuten opnieuw uit."
)

router = APIRouter(
    prefix="/accounts/{account_id}", dependencies=[Depends(current_viewer), Depends(verify_csrf)]
)


def back_to_account(account_id: int) -> RedirectResponse:
    """Return to the account page after an action."""
    return RedirectResponse(f"/accounts/{account_id}", status_code=HTTP_SEE_OTHER)


def connection_result(session_key: str) -> tuple[bool | None, str]:
    """Ask Sports Tracker for one workout; return (key accepted, message for the user)."""
    try:
        with build_client(session_key) as client:
            client.check_connection()
    except AuthenticationError:
        return False, "Sports Tracker weigert de sessiesleutel. Vul een nieuwe sleutel in."
    except SportsTrackerError as error:
        return None, f"Sports Tracker is niet bereikbaar: {error}"
    return True, "Verbinding in orde: Sports Tracker accepteert de sessiesleutel."


@router.post("/test")
def test_connection(
    request: Request, session: DatabaseSession, account: ExistingAccount
) -> Response:
    """Check whether Sports Tracker accepts the account's session key (one request)."""
    try:
        session_key = session_key_of(account)
    except (EncryptionKeyError, SecretUnreadableError):
        session_key = None
    if not session_key:
        flash(request, "Er is geen bruikbare sessiesleutel. Vul de sleutel opnieuw in.", "error")
        return back_to_account(account.id)
    accepted, message = connection_result(session_key)
    if accepted is not None:
        set_needs_new_key(session, account.id, not accepted)
        session.commit()
    flash(request, message, "success" if accepted else "error")
    return back_to_account(account.id)


@router.post("/sync")
def synchronise_now(
    request: Request, session: DatabaseSession, account: ExistingAccount
) -> Response:
    """Ask the worker to synchronise this account."""
    if queue_sync(session, account.id):
        session.commit()
        flash(request, "Synchronisatie aangevraagd. De worker begint binnen een minuut.", "success")
    else:
        flash(request, "Er staat al een synchronisatie klaar of die loopt nog.", "info")
    return back_to_account(account.id)


def estimate_levels(
    request: Request, session: DatabaseSession, account: Account, form: dict, result: FormResult
) -> Response:
    """The account page with the profile form filled in with estimated alpha1 levels."""
    valid_from = result.values.get("valid_from", date.today())
    suggestion = suggest_alpha1_levels(session, account.id, valid_from, display_zone())
    filled = form_with_suggestion(form, valid_from, suggestion)
    return render_account_page(request, session, account, AccountForms(profile=filled))


@router.post("/profiles", response_model=None)
def add_profile(
    request: Request, session: DatabaseSession, account: ExistingAccount, form: FormFields
) -> Response:
    """Save a profile (one with the same start date is replaced), or only estimate its alpha1
    levels and show the form again with them filled in."""
    result = parse_profile_form(form, date.today())
    if form.get("action") == ESTIMATE_ACTION:
        return estimate_levels(request, session, account, form, result)
    if result.errors:
        return render_account_page(request, session, account, AccountForms(profile=result))
    save_profile(session, account.id, result.values)
    session.commit()
    flash(request, "Profiel opgeslagen.", "success")
    return back_to_account(account.id)


@router.post("/profiles/{profile_id}/delete")
def remove_profile(
    request: Request, session: DatabaseSession, account: ExistingAccount, profile_id: int
) -> Response:
    """Delete one profile of the account."""
    delete_profile(session, account.id, profile_id)
    session.commit()
    flash(request, "Profiel verwijderd.", "success")
    return back_to_account(account.id)


@router.post("/zones", response_model=None)
def save_zones(
    request: Request, session: DatabaseSession, account: ExistingAccount, form: FormFields
) -> Response:
    """Store the account's own zones (or the default) and recalculate its workouts."""
    result = parse_account_zone_form(form)
    if result.errors:
        return render_account_page(request, session, account, AccountForms(zones=result))
    zones = result.values["zones"]
    set_zone_model(session, account, zone_model_json(zones) if zones else None)
    clear_metrics(session, account.id)
    session.commit()
    flash(request, ZONES_SAVED_MESSAGE, "success")
    return back_to_account(account.id)
