"""Read and check the account and profile forms. Pure: form fields in, values and errors out.

Error messages are Dutch, because the UI shows them.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from move.web.formatting import dutch_decimal

SEXES = {"male": "Man", "female": "Vrouw"}
MAX_DISPLAY_NAME_LENGTH = 100
OLDEST_BIRTH_YEAR = 1900
HEADER_PREFIX = "sttauthorization:"


@dataclass(frozen=True)
class NumberRule:
    """Type, allowed range and Dutch label of a numeric form field."""

    kind: type
    minimum: float
    maximum: float
    label: str
    required: bool = False


@dataclass
class FormResult:
    """The checked values, per field what is wrong with it, and remarks to show with the form."""

    values: dict[str, Any] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


PROFILE_NUMBERS = {
    "weight_kg": NumberRule(float, 20, 300, "Gewicht"),
    "hr_max": NumberRule(int, 100, 230, "HRmax"),
    "hr_rest": NumberRule(int, 25, 120, "Rusthartslag"),
    "vo2max": NumberRule(float, 10, 95, "VO2max"),
    "ftp_w": NumberRule(int, 30, 800, "FTP"),
    "alpha1_aerobic": NumberRule(float, 0.4, 1.5, "α1 bij de aerobe drempel"),
    "alpha1_anaerobic": NumberRule(float, 0.2, 1.2, "α1 bij de anaerobe drempel"),
}
DEFAULT_ALPHA1_LEVELS = {"alpha1_aerobic": 0.75, "alpha1_anaerobic": 0.5}


def parse_number(raw: str, rule: NumberRule) -> tuple[float | int | None, str | None]:
    """Return (value, None) or (None, error); an empty optional field gives (None, None)."""
    text = raw.strip().replace(",", ".")
    if not text:
        return None, f"{rule.label} is verplicht." if rule.required else None
    try:
        value = rule.kind(text)
    except ValueError:
        return None, f"{rule.label} moet een {'heel ' if rule.kind is int else ''}getal zijn."
    if not rule.minimum <= value <= rule.maximum:
        return None, f"{rule.label} moet tussen {rule.minimum:g} en {rule.maximum:g} liggen."
    return value, None


def add_number(result: FormResult, form: Mapping[str, str], name: str, rule: NumberRule) -> None:
    """Parse one numeric field into the result."""
    value, error = parse_number(form.get(name, ""), rule)
    if error:
        result.errors[name] = error
    else:
        result.values[name] = value


def add_valid_from(result: FormResult, form: Mapping[str, str]) -> None:
    """Parse the start date of a profile (yyyy-mm-dd, as the date picker sends it)."""
    try:
        result.values["valid_from"] = date.fromisoformat(form.get("valid_from", "").strip())
    except ValueError:
        result.errors["valid_from"] = "Vul een geldige ingangsdatum in."


def parse_profile_form(form: Mapping[str, str], today: date) -> FormResult:
    """Check a profile form: start date, sex, birth year and the optional physiology."""
    result = FormResult()
    add_valid_from(result, form)
    if form.get("sex") in SEXES:
        result.values["sex"] = form["sex"]
    else:
        result.errors["sex"] = "Kies een geslacht."
    birth_year = NumberRule(int, OLDEST_BIRTH_YEAR, today.year, "Geboortejaar", required=True)
    add_number(result, form, "birth_year", birth_year)
    for name, rule in PROFILE_NUMBERS.items():
        add_number(result, form, name, rule)
    check_heart_rate_reserve(result)
    check_alpha1_levels(result)
    return result


def check_heart_rate_reserve(result: FormResult) -> None:
    """The resting heart rate must lie below HRmax, or the heart rate reserve is zero or less."""
    hr_rest, hr_max = result.values.get("hr_rest"), result.values.get("hr_max")
    if hr_rest is not None and hr_max is not None and hr_rest >= hr_max:
        result.errors["hr_rest"] = "De rusthartslag moet lager zijn dan HRmax."


def check_alpha1_levels(result: FormResult) -> None:
    """alpha1 falls with intensity, so the aerobic level (or 0.75) must lie above the anaerobic
    level (or 0.5)."""
    if any(name in result.errors for name in DEFAULT_ALPHA1_LEVELS):
        return
    aerobic, anaerobic = (
        default if result.values.get(name) is None else result.values[name]
        for name, default in DEFAULT_ALPHA1_LEVELS.items()
    )
    if anaerobic >= aerobic:
        aerobic_text = dutch_decimal(aerobic, 2)
        result.errors["alpha1_anaerobic"] = (
            f"α1 bij de anaerobe drempel moet lager zijn dan bij de aerobe ({aerobic_text})."
        )


def clean_session_key(raw: str) -> str:
    """Strip spaces and a pasted 'STTAuthorization:' header name from a session key."""
    key = raw.strip()
    if key.lower().startswith(HEADER_PREFIX):
        key = key[len(HEADER_PREFIX) :].strip()
    return key


def parse_owner(form: Mapping[str, str], owner_ids: set[int]) -> tuple[int | None, str | None]:
    """The chosen owner of an account: a user id, or None for the admin; with an error."""
    owner = form.get("owner", "")
    if not owner:
        return None, None
    if owner.isdecimal() and int(owner) in owner_ids:
        return int(owner), None
    return None, "Kies een bestaande gebruiker."


def parse_account_form(form: Mapping[str, str], is_new: bool) -> FormResult:
    """Check an account form; a new account needs a session key, an edit may keep the old one."""
    result = FormResult()
    display_name = form.get("display_name", "").strip()
    if not 0 < len(display_name) <= MAX_DISPLAY_NAME_LENGTH:
        result.errors["display_name"] = "Vul een naam in van maximaal 100 tekens."
    session_key = clean_session_key(form.get("session_key", ""))
    if is_new and not session_key:
        result.errors["session_key"] = "Vul de sessiesleutel in."
    result.values.update(
        display_name=display_name, session_key=session_key or None, is_active="is_active" in form
    )
    return result
