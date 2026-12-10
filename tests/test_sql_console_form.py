"""The SQL field's checks: one statement, no transaction control, writes only when ticked."""

from move.web.sql_console_form import parse_sql_form


def test_one_statement_may_end_with_a_semicolon() -> None:
    result = parse_sql_form({"sql": "  SELECT 1;  \n"})
    assert result.errors == {}
    assert result.values == {"statement": "SELECT 1", "allow_writes": False}


def test_changes_are_allowed_only_when_ticked() -> None:
    assert parse_sql_form({"sql": "DELETE FROM x", "allow_writes": "on"}).values["allow_writes"]


def test_an_empty_field_or_a_second_statement_is_refused() -> None:
    assert "Typ een SQL-commando" in parse_sql_form({"sql": " ; "}).errors["sql"]
    second = parse_sql_form({"sql": "SELECT 1; COMMIT; DELETE FROM accounts"})
    assert "één commando" in second.errors["sql"]


def test_transaction_control_and_connection_settings_are_refused() -> None:
    for statement in ("COMMIT", "rollback", "BEGIN", "SET statement_timeout = 0", "RESET ALL"):
        assert "regelt Move zelf" in parse_sql_form({"sql": statement}).errors["sql"]


def test_comments_before_the_command_do_not_hide_it() -> None:
    hidden = (
        "-- even\nCOMMIT",
        "/* a /* nested */ comment */ SET role = x",
        "/**/begin",
        "COMMIT/**/",
    )
    for statement in hidden:
        assert "regelt Move zelf" in parse_sql_form({"sql": statement}).errors["sql"]
    assert parse_sql_form({"sql": "-- telling\nSELECT 1"}).errors == {}
