"""The user forms: usernames, passwords and the 'mag alles zien' checkboxes."""

import pytest

from move.web.user_forms import (
    map_and_plans_users,
    parse_new_user,
    parse_password_change,
    users_who_see_all,
)

ADMIN = "admin"
GOOD_PASSWORD = "lang-genoeg-1"


def test_new_user_is_stored_in_lower_case() -> None:
    result = parse_new_user({"username": "  Piet ", "password": GOOD_PASSWORD}, ADMIN)
    assert result.errors == {} and result.values["username"] == "piet"


@pytest.mark.parametrize(
    ("username", "message"),
    [
        ("", "Vul een gebruikersnaam in."),
        ("Admin", "Dit is de naam van de beheerder."),
        ("piet\tjansen", "onzichtbare tekens"),
        ("p" * 51, "hoogstens 50 tekens"),
    ],
)
def test_new_user_needs_a_valid_username(username: str, message: str) -> None:
    result = parse_new_user({"username": username, "password": GOOD_PASSWORD}, ADMIN)
    assert message in result.errors["username"]


@pytest.mark.parametrize("username", ["jan willem", "rené", "jan@voorbeeld.nl", "o'brien"])
def test_spaces_accents_and_email_addresses_are_allowed(username: str) -> None:
    result = parse_new_user({"username": username, "password": GOOD_PASSWORD}, ADMIN)
    assert result.errors == {} and result.values["username"] == username


def test_new_user_needs_a_password_of_ten_characters() -> None:
    result = parse_new_user({"username": "piet", "password": "kort"}, ADMIN)
    assert result.errors == {"password": "Een wachtwoord heeft minstens 10 tekens."}


def test_new_password_must_be_typed_twice_the_same() -> None:
    form = {"current_password": "oud", "new_password": GOOD_PASSWORD, "repeat_password": "anders"}
    assert parse_password_change(form).errors == {
        "repeat_password": "De twee nieuwe wachtwoorden zijn niet gelijk."
    }


def test_new_password_must_differ_from_the_current_one() -> None:
    form = {key: GOOD_PASSWORD for key in ("current_password", "new_password", "repeat_password")}
    assert "ander wachtwoord" in parse_password_change(form).errors["new_password"]


def test_ticked_checkboxes_give_user_ids() -> None:
    form = {"see_all_3": "on", "see_all_12": "on", "see_all_x": "on", "csrf_token": "t"}
    assert users_who_see_all(form) == {3, 12}


def test_users_who_see_only_map_and_plans_come_from_their_checkboxes() -> None:
    form = {"map_and_plans_4": "on", "see_all_5": "on", "map_and_plans_y": "on"}
    assert map_and_plans_users(form) == {4}


def test_a_new_user_may_see_only_map_and_plans() -> None:
    form = {"username": "kees", "password": "tijdelijk-123", "map_and_plans_only": "on"}
    assert parse_new_user(form, "admin").values["map_and_plans_only"] is True
    del form["map_and_plans_only"]
    assert parse_new_user(form, "admin").values["map_and_plans_only"] is False
