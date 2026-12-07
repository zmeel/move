"""The SQL field on the settings page (admin only): run one statement and show the result."""

import logging
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

from move.db.queries.sql_console import SqlResult, run_sql
from move.web.auth import verify_csrf
from move.web.dependencies import DatabaseSession, FormFields
from move.web.routes.settings import render_settings
from move.web.sql_console_form import parse_sql_form
from move.web.viewer import require_admin

MAX_CELL_LENGTH = 200
NULL_TEXT = "NULL"
logger = logging.getLogger(__name__)
router = APIRouter(dependencies=[Depends(require_admin), Depends(verify_csrf)])


def cell_text(value: Any) -> str:
    """A value as text, cut off after 200 characters (JSON, routes)."""
    if value is None:
        return NULL_TEXT
    if isinstance(value, bytes):
        return f"<{len(value)} bytes>"
    text = str(value)
    return text if len(text) <= MAX_CELL_LENGTH else text[:MAX_CELL_LENGTH] + "…"


def result_view(result: SqlResult) -> dict:
    """The result with every cell as text."""
    rows = [[cell_text(value) for value in row] for row in result.rows]
    return {"result": result, "rows": rows}


@router.post("/settings/sql", response_class=HTMLResponse)
def run_statement(request: Request, session: DatabaseSession, form: FormFields) -> HTMLResponse:
    """Run the statement; a change is committed only when the admin allowed changes."""
    parsed = parse_sql_form(form)
    sql = {"statement": parsed.values["statement"], "allow_writes": parsed.values["allow_writes"]}
    if parsed.errors:
        return render_settings(request, session, sql=sql | {"error": parsed.errors["sql"]})
    result = run_sql(session, parsed.values["statement"], parsed.values["allow_writes"])
    if parsed.values["allow_writes"] and result.error is None:
        session.commit()
    logger.info(
        "SQL field: %s (changes allowed: %s)", result.command or "error", sql["allow_writes"]
    )
    return render_settings(request, session, sql=sql | result_view(result))
