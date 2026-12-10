"""Read and check the user forms. Pure: form fields in, values and errors out (Dutch messages)."""

from collections.abc import Mapping

from move.config import MAX_USERNAME_LENGTH
from move.web.forms import FormResult

MIN_PASSWORD_LENGTH = 10
SEE_ALL_PREFIX = "see_all_"  # checkbox see_all_<user id> on the settings page
USERNAME_RULE = "Een gebruikersnaam mag geen onzichtbare tekens bevatten, zoals een tab."


def password_error(password: str) -> str | None:
    """What is wrong with a new password, or None."""
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Een wachtwoord heeft minstens {MIN_PASSWORD_LENGTH} tekens."
    return None


def username_error(username: str, admin_username: str) -> str | None:
    """What is wrong with a new username (already lower case), or None.

    Any visible character is allowed (spaces, accents, an e-mail address), only not tabs or
    other invisible characters. Templates escape the name, so it is safe on every page.
    """
    if not username:
        return "Vul een gebruikersnaam in."
    if len(username) > MAX_USERNAME_LENGTH:
        return f"Een gebruikersnaam heeft hoogstens {MAX_USERNAME_LENGTH} tekens."
    if not username.isprintable():
        return USERNAME_RULE
    if username == admin_username.lower():
        return "Dit is de naam van de beheerder."
    return None


def parse_new_user(form: Mapping[str, str], admin_username: str) -> FormResult:
    """A new user: username and temporary password."""
    username = form.get("username", "").strip().lower()
    password = form.get("password", "")
    errors = {
        "username": username_error(username, admin_username),
        "password": password_error(password),
    }
    values = {"username": username, "password": password}
    return FormResult(values, {name: error for name, error in errors.items() if error})


def parse_password_change(form: Mapping[str, str]) -> FormResult:
    """A new password, typed twice; checking the current password needs the database."""
    new_password = form.get("new_password", "")
    errors = {"new_password": password_error(new_password)}
    if not errors["new_password"] and new_password != form.get("repeat_password", ""):
        errors["repeat_password"] = "De twee nieuwe wachtwoorden zijn niet gelijk."
    if not errors["new_password"] and new_password == form.get("current_password", ""):
        errors["new_password"] = "Kies een ander wachtwoord dan het huidige."
    values = {"current_password": form.get("current_password", ""), "new_password": new_password}
    return FormResult(values, {name: error for name, error in errors.items() if error})


def users_who_see_all(form: Mapping[str, str]) -> set[int]:
    """The ids of the users whose checkbox 'mag alles zien' is ticked."""
    user_ids = set()
    for name in form:
        suffix = name.removeprefix(SEE_ALL_PREFIX)
        if name.startswith(SEE_ALL_PREFIX) and suffix.isdecimal():
            user_ids.add(int(suffix))
    return user_ids
