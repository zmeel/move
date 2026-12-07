"""Check the SQL typed on the settings page before it runs. Pure: form fields in, result out.

Only one statement at a time, and no transaction control: Move runs the statement in its own
savepoint, and a COMMIT or a second statement could escape the read-only protection.
"""

from collections.abc import Mapping
from typing import Any

from move.web.forms import FormResult

MAX_SQL_LENGTH = 20_000
STATEMENT_SEPARATOR = ";"
# Commands that end, start or change the transaction or the connection itself.
BLOCKED_FIRST_WORDS = frozenset(
    {"BEGIN", "START", "COMMIT", "END", "ROLLBACK", "ABORT", "SAVEPOINT", "RELEASE", "PREPARE"}
    | {"SET", "RESET", "DISCARD"}
)


def single_statement(sql: str) -> str:
    """The statement without trailing semicolons and whitespace."""
    return sql.strip().rstrip(STATEMENT_SEPARATOR + " \t\r\n").strip()


def statement_error(statement: str) -> str | None:
    """Why the statement may not run, or None."""
    if not statement:
        return "Typ een SQL-commando."
    if len(statement) > MAX_SQL_LENGTH:
        return f"Het commando is langer dan {MAX_SQL_LENGTH} tekens."
    if STATEMENT_SEPARATOR in statement:
        return "Voer één commando tegelijk uit: een puntkomma mag alleen aan het eind staan."
    if statement.split(maxsplit=1)[0].upper() in BLOCKED_FIRST_WORDS:
        return "Transacties en verbindingsinstellingen regelt Move zelf; laat dit commando weg."
    return None


def parse_sql_form(form: Mapping[str, Any]) -> FormResult:
    """The statement and whether it may change data; an error under 'sql' when it may not run."""
    statement = single_statement(str(form.get("sql", "")))
    values = {"statement": statement, "allow_writes": form.get("allow_writes") == "on"}
    error = statement_error(statement)
    return FormResult(values, {"sql": error} if error else {})
