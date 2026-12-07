"""The SQL field on the settings page: read-only by default, changes only when allowed."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from move.db.models import Account
from move.db.queries.accounts import create_account
from tests.user_helpers import admin_client, client_as, new_user
from tests.web_helpers import csrf_from

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]


@pytest.fixture
def account_id(session: Session) -> int:
    """One account to read and rename."""
    return create_account(session, "Wandelaar", "fake-key").id


def run(client: TestClient, sql: str, allow_writes: bool = False) -> str:
    """Submit the SQL field and return the page."""
    form = {"sql": sql, "csrf_token": csrf_from(client, "/settings")}
    if allow_writes:
        form["allow_writes"] = "on"
    return client.post("/settings/sql", data=form).text


def test_a_query_shows_its_columns_and_rows(session: Session, account_id) -> None:
    page = run(
        admin_client(session), "SELECT display_name, 'a%' LIKE 'a%' AS percent FROM accounts"
    )
    assert "<th>display_name</th>" in page and "<td>Wandelaar</td>" in page
    assert "<td>True</td>" in page and "1 rij, alleen gelezen" in page


def test_a_change_without_permission_is_refused_and_undone(session: Session, account_id) -> None:
    page = run(
        admin_client(session), f"UPDATE accounts SET display_name = 'X' WHERE id = {account_id}"
    )
    assert "read-only transaction" in page and "Wijzigingen toestaan" in page
    session.expire_all()
    assert session.get(Account, account_id).display_name == "Wandelaar"


def test_an_allowed_change_is_stored(session: Session, account_id) -> None:
    sql = f"UPDATE accounts SET display_name = 'Fietser' WHERE id = {account_id}"
    assert "UPDATE: 1 rij, opgeslagen" in run(admin_client(session), sql, allow_writes=True)
    session.expire_all()
    assert session.get(Account, account_id).display_name == "Fietser"


def test_long_results_stop_at_500_rows_and_errors_are_shown(session: Session) -> None:
    client = admin_client(session)
    assert "alleen de eerste 500 getoond" in run(client, "SELECT * FROM generate_series(1, 600)")
    assert "does not exist" in run(client, "SELECT * FROM no_such_table")
    assert "één commando" in run(client, "SELECT 1; SELECT 2")


def test_only_the_admin_can_run_sql(session: Session) -> None:
    new_user(session, "piet")
    piet = client_as(session, "piet")
    response = piet.post("/settings/sql", data={"sql": "SELECT 1", "csrf_token": "x"})
    assert response.status_code in (403, 404)
    assert piet.get("/settings").status_code in (403, 404)
