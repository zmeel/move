"""Check the SQL typed on the settings page before it runs. Pure: form fields in, result out.

Only one statement at a time, and no transaction control: Move runs the statement in its own
savepoint, and a COMMIT or a second statement could escape the read-only protection.
"""

import re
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

LINE_COMMENT, BLOCK_START, BLOCK_END = "--", "/*", "*/"
LEADING_WORD = re.compile(r"[A-Za-z_]+")


def end_of_block_comment(text: str) -> int:
    """Index just after the block comment that opens text; PostgreSQL lets them nest."""
    depth, index = 0, 0
    while index < len(text):
        pair = text[index : index + 2]
        if pair in (BLOCK_START, BLOCK_END):
            depth += 1 if pair == BLOCK_START else -1
            index += 2
            if depth == 0:
                return index
        else:
            index += 1
    return len(text)


def without_leading_comments(statement: str) -> str:
    """The statement from its first word on, after any -- and /* */ comments."""
    text = statement.lstrip()
    while text.startswith((LINE_COMMENT, BLOCK_START)):
        if text.startswith(LINE_COMMENT):
            text = text.partition("\n")[2]
        else:
            text = text[end_of_block_comment(text) :]
        text = text.lstrip()
    return text


def first_word(statement: str) -> str:
    """The command word in capitals, comments skipped; empty when there is none."""
    match = LEADING_WORD.match(without_leading_comments(statement))
    return match.group().upper() if match else ""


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
    if first_word(statement) in BLOCKED_FIRST_WORDS:
        return "Transacties en verbindingsinstellingen regelt Move zelf; laat dit commando weg."
    return None


def parse_sql_form(form: Mapping[str, Any]) -> FormResult:
    """The statement and whether it may change data; an error under 'sql' when it may not run."""
    statement = single_statement(str(form.get("sql", "")))
    values = {"statement": statement, "allow_writes": form.get("allow_writes") == "on"}
    error = statement_error(statement)
    return FormResult(values, {"sql": error} if error else {})
