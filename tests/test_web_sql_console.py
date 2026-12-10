"""The SQL field on the settings page: read-only by default, changes only when allowed, and
never with superuser rights. It uses a connection of its own, so test data is committed."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from move.db.models import Account
from move.db.queries.accounts import create_account
from move.web.routes.sql_console import console_engine
from tests.user_helpers import admin_client, client_as, new_user
from tests.web_helpers import csrf_from

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]
LOCK_KEY = 4242


@pytest.fixture
def account_id(engine: Engine) -> Iterator[int]:
    """One committed account to read and rename, removed again afterwards."""
    with Session(engine) as session:
        new_id = create_account(session, "Wandelaar", "fake-key").id
        session.commit()
    yield new_id
    with Session(engine) as session:
        session.delete(session.get(Account, new_id))
        session.commit()


@pytest.fixture
def client(session: Session, engine: Engine) -> TestClient:
    """The admin, with the SQL field on the test database."""
    admin = admin_client(session)
    admin.app.dependency_overrides[console_engine] = lambda: engine
    return admin


def run(client: TestClient, sql: str, allow_writes: bool = False) -> str:
    """Submit the SQL field and return the page."""
    form = {"sql": sql, "csrf_token": csrf_from(client, "/settings")}
    if allow_writes:
        form["allow_writes"] = "on"
    return client.post("/settings/sql", data=form).text


def display_name(engine: Engine, account_id: int) -> str:
    """The committed name of the account."""
    with Session(engine) as session:
        return session.get(Account, account_id).display_name


def test_a_query_shows_its_columns_and_rows(client: TestClient, account_id) -> None:
    sql = f"SELECT display_name, 'a%' LIKE 'a%' AS percent FROM accounts WHERE id = {account_id}"
    page = run(client, sql)
    assert "<th>display_name</th>" in page and "<td>Wandelaar</td>" in page
    assert "<td>True</td>" in page and "1 rij, alleen gelezen" in page


def test_a_change_without_permission_is_refused(client, engine, account_id) -> None:
    page = run(client, f"UPDATE accounts SET display_name = 'X' WHERE id = {account_id}")
    assert "read-only transaction" in page and "Wijzigingen toestaan" in page
    assert display_name(engine, account_id) == "Wandelaar"


def test_an_allowed_change_is_stored(client, engine, account_id) -> None:
    sql = f"UPDATE accounts SET display_name = 'Fietser' WHERE id = {account_id}"
    assert "UPDATE: 1 rij, opgeslagen" in run(client, sql, allow_writes=True)
    assert display_name(engine, account_id) == "Fietser"


def test_a_change_in_a_with_clause_works_too(client, engine, account_id) -> None:
    sql = (
        f"WITH renamed AS (UPDATE accounts SET display_name = 'Loper' WHERE id = {account_id} "
        "RETURNING id) SELECT count(*) AS renamed FROM renamed"
    )
    assert "<td>1</td>" in run(client, sql, allow_writes=True)
    assert display_name(engine, account_id) == "Loper"


def test_long_results_stop_at_500_rows_and_errors_are_shown(client: TestClient) -> None:
    assert "alleen de eerste 500 getoond" in run(
        client, "SELECT * FROM generate_series(1, 9999999)"
    )
    assert "does not exist" in run(client, "SELECT * FROM no_such_table")
    assert "één commando" in run(client, "SELECT 1; SELECT 2")


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT pg_read_file('/etc/hostname')",
        "COPY (SELECT 1) TO PROGRAM 'true'",
        "SELECT set_config('role', current_user, true)",
        "DO $$ BEGIN END $$",
    ],
)
def test_superuser_rights_are_out_of_reach(client: TestClient, sql: str) -> None:
    assert "permission denied" in run(client, sql, allow_writes=True)


def test_a_session_lock_does_not_outlive_the_statement(client, engine) -> None:
    run(client, f"SELECT pg_advisory_lock({LOCK_KEY})")
    with engine.connect() as connection:
        assert connection.scalar(select(func.pg_try_advisory_lock(LOCK_KEY))) is True
        connection.scalar(select(func.pg_advisory_unlock(LOCK_KEY)))


def test_only_the_admin_can_run_sql(session: Session) -> None:
    new_user(session, "piet")
    piet = client_as(session, "piet")
    response = piet.post("/settings/sql", data={"sql": "SELECT 1", "csrf_token": "x"})
    assert response.status_code in (403, 404)
    assert piet.get("/settings").status_code in (403, 404)
