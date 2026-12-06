"""Build the page of one account: its settings, profiles, actions and sync history."""

from dataclasses import dataclass
from datetime import date

from fastapi import Request
from fastapi.responses import HTMLResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from move.analysis.hr_max import tanaka_hr_max
from move.db.models import Account, AthleteProfile, Workout
from move.db.queries.profiles import ProfileSuggestions, list_profiles, profile_suggestions
from move.db.queries.sync_runs import recent_runs
from move.db.queries.users import user_choices
from move.web.forms import SEXES, FormResult
from move.web.templating import templates

HTTP_OK = 200
HTTP_UNPROCESSABLE = 422


@dataclass(frozen=True)
class ProfileRow:
    """A profile as the page shows it, with HRmax estimated when it is missing."""

    profile: AthleteProfile
    sex_label: str
    hr_max_bpm: int
    hr_max_is_estimate: bool


def profile_row(profile: AthleteProfile) -> ProfileRow:
    """Show the HRmax of a profile, or Tanaka's estimate at the profile's start date."""
    sex_label = SEXES.get(profile.sex, profile.sex)
    if profile.hr_max is not None:
        return ProfileRow(profile, sex_label, profile.hr_max, False)
    age_years = profile.valid_from.year - profile.birth_year
    return ProfileRow(profile, sex_label, tanaka_hr_max(age_years), True)


def default_account_form(account: Account) -> FormResult:
    """The account form filled with the current values (never the session key)."""
    values = {"display_name": account.display_name, "is_active": account.is_active}
    return FormResult(values={**values, "user_id": account.user_id})


def owner_choices(request: Request, session: Session) -> list[tuple[int, str]] | None:
    """The users the admin can give an account to; None hides the choice from other users.

    Only decides what the form shows: saving an owner checks the viewer again.
    """
    is_admin = request.session.get("user_id") is None  # as in move.web.viewer
    return user_choices(session) if is_admin else None


def default_profile_form(suggestions: ProfileSuggestions) -> FormResult:
    """A new profile starting today, with HRmax and VO2max as Suunto knows them."""
    values = {
        "valid_from": date.today(),
        "hr_max": suggestions.hr_max,
        "vo2max": suggestions.vo2max,
    }
    return FormResult(values=values)


def workout_count(session: Session, account_id: int) -> int:
    """Return the number of imported workouts of an account."""
    query = select(func.count()).select_from(Workout).where(Workout.account_id == account_id)
    return session.scalar(query)


def account_page_context(
    request: Request,
    session: Session,
    account: Account,
    account_form: FormResult | None,
    profile_form: FormResult | None,
) -> dict:
    """Collect everything the account page shows."""
    suggestions = profile_suggestions(session, account.id)
    return {
        "account": account,
        "account_form": account_form or default_account_form(account),
        "profile_form": profile_form or default_profile_form(suggestions),
        "profiles": [profile_row(profile) for profile in list_profiles(session, account.id)],
        "suggestions": suggestions,
        "runs": recent_runs(session, account.id),
        "workout_count": workout_count(session, account.id),
        "owners": owner_choices(request, session),
    }


def render_account_page(
    request: Request,
    session: Session,
    account: Account,
    account_form: FormResult | None = None,
    profile_form: FormResult | None = None,
) -> HTMLResponse:
    """Render the account page; a form with errors gives status 422."""
    context = account_page_context(request, session, account, account_form, profile_form)
    forms = (account_form, profile_form)
    has_errors = any(form is not None and form.errors for form in forms)
    status_code = HTTP_UNPROCESSABLE if has_errors else HTTP_OK
    return templates.TemplateResponse(
        request, "account_detail.html", context, status_code=status_code
    )
