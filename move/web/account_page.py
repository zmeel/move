"""Build the page of one account: its settings, profiles, actions and sync history."""

from dataclasses import dataclass
from datetime import date

from fastapi import Request
from fastapi.responses import HTMLResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from move.analysis.hr_max import tanaka_hr_max
from move.analysis.workout_intensity import ZoneModel
from move.db.models import Account, AthleteProfile, Workout
from move.db.queries.profiles import ProfileSuggestions, list_profiles, profile_suggestions
from move.db.queries.sync_runs import recent_runs
from move.db.queries.users import account_owner_choices
from move.metrics.settings import load_analysis_settings, own_zone_model
from move.web.analyses.intensity_tab import zone_model_text
from move.web.formatting import dutch_decimal
from move.web.forms import DEFAULT_ALPHA1_LEVELS, SEXES, FormResult
from move.web.settings_forms import DEFAULT_ZONES, zone_limit_names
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
    alpha1_text: str


def alpha1_levels_text(profile: AthleteProfile) -> str:
    """The profile's alpha1 levels as 'aerobic / anaerobic', 'standaard' when it sets none."""
    if profile.alpha1_aerobic is None and profile.alpha1_anaerobic is None:
        return "standaard"
    aerobic = profile.alpha1_aerobic or DEFAULT_ALPHA1_LEVELS["alpha1_aerobic"]
    anaerobic = profile.alpha1_anaerobic or DEFAULT_ALPHA1_LEVELS["alpha1_anaerobic"]
    return f"{dutch_decimal(aerobic, 2)} / {dutch_decimal(anaerobic, 2)}"


def profile_row(profile: AthleteProfile) -> ProfileRow:
    """Show the HRmax of a profile, or Tanaka's estimate at the profile's start date."""
    sex_label = SEXES.get(profile.sex, profile.sex)
    alpha1_text = alpha1_levels_text(profile)
    if profile.hr_max is not None:
        return ProfileRow(profile, sex_label, profile.hr_max, False, alpha1_text)
    age_years = profile.valid_from.year - profile.birth_year
    return ProfileRow(profile, sex_label, tanaka_hr_max(age_years), True, alpha1_text)


def default_account_form(account: Account) -> FormResult:
    """The account form filled with the current values (never the session key)."""
    values = {"display_name": account.display_name, "is_active": account.is_active}
    return FormResult(values={**values, "user_id": account.user_id})


def owner_choices(request: Request, session: Session) -> list[tuple[int, str]] | None:
    """The users the admin can give an account to; None hides the choice from other users.

    Only decides what the form shows: saving an owner checks the viewer again.
    """
    is_admin = request.session.get("user_id") is None  # as in move.web.viewer
    return account_owner_choices(session) if is_admin else None


def default_profile_form(
    suggestions: ProfileSuggestions, latest: AthleteProfile | None
) -> FormResult:
    """A new profile starting today, with HRmax and VO2max as Suunto knows them and the alpha1
    levels of the latest profile, so a new weight does not silently drop measured levels."""
    values = {
        "valid_from": date.today(),
        "hr_max": suggestions.hr_max,
        "vo2max": suggestions.vo2max,
        "alpha1_aerobic": latest.alpha1_aerobic if latest else None,
        "alpha1_anaerobic": latest.alpha1_anaerobic if latest else None,
    }
    return FormResult(values=values)


def zone_form_values(method: str, zones: ZoneModel) -> dict:
    """The zone form: the choice and the six limits to show."""
    limits = dict(zip(zone_limit_names(), zones.limits_pct, strict=True))
    return {"method": method, **limits}


def default_zone_form(account: Account, default_zones: ZoneModel) -> FormResult:
    """The account's own zones, or the default ones when it has none."""
    own = own_zone_model(account)
    if own is None:
        return FormResult(values=zone_form_values(DEFAULT_ZONES, default_zones))
    return FormResult(values=zone_form_values(own.method, own))


def workout_count(session: Session, account_id: int) -> int:
    """Return the number of imported workouts of an account."""
    query = select(func.count()).select_from(Workout).where(Workout.account_id == account_id)
    return session.scalar(query)


@dataclass(frozen=True)
class AccountForms:
    """Forms sent back with errors; None shows the form with the current values."""

    account: FormResult | None = None
    profile: FormResult | None = None
    zones: FormResult | None = None

    @property
    def has_errors(self) -> bool:
        """True when one of the forms has an error (the page then answers 422)."""
        forms = (self.account, self.profile, self.zones)
        return any(form is not None and form.errors for form in forms)


def forms_context(
    session: Session, account: Account, forms: AccountForms, profiles: list[AthleteProfile]
) -> dict:
    """The three forms of the page, filled with the current values unless sent back."""
    default_zones = load_analysis_settings(session).zones
    suggestions = profile_suggestions(session, account.id)
    latest = profiles[0] if profiles else None
    return {
        "account_form": forms.account or default_account_form(account),
        "profile_form": forms.profile or default_profile_form(suggestions, latest),
        "zone_form": forms.zones or default_zone_form(account, default_zones),
        "default_zone_text": zone_model_text(default_zones.limits_pct, default_zones.method),
        "suggestions": suggestions,
    }


def account_page_context(
    request: Request, session: Session, account: Account, forms: AccountForms
) -> dict:
    """Collect everything the account page shows."""
    profiles = list_profiles(session, account.id)
    return {
        "account": account,
        **forms_context(session, account, forms, profiles),
        "profiles": [profile_row(profile) for profile in profiles],
        "runs": recent_runs(session, account.id),
        "workout_count": workout_count(session, account.id),
        "owners": owner_choices(request, session),
    }


def render_account_page(
    request: Request, session: Session, account: Account, forms: AccountForms | None = None
) -> HTMLResponse:
    """Render the account page; a form with errors gives status 422."""
    forms = forms or AccountForms()
    context = account_page_context(request, session, account, forms)
    status_code = HTTP_UNPROCESSABLE if forms.has_errors else HTTP_OK
    return templates.TemplateResponse(
        request, "account_detail.html", context, status_code=status_code
    )
