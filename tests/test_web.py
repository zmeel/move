"""The web app starts, shows the start page and reports its health."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from move.db.session import get_session
from move.web.app import create_app
from tests.conftest import latest_revision

UNREACHABLE_DATABASE = "postgresql+psycopg://nobody:secret@127.0.0.1:1/missing"


def client_with_engine(engine: Engine) -> TestClient:
    """Return a test client whose database sessions use the given engine."""

    def session_override() -> Iterator[Session]:
        with Session(bind=engine) as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_session] = session_override
    return TestClient(app)


def test_home_page_is_dutch_and_mentions_move() -> None:
    response = TestClient(create_app()).get("/")
    assert response.status_code == 200
    assert '<html lang="nl">' in response.text
    assert "Move draait" in response.text


def test_health_reports_unavailable_database() -> None:
    engine = create_engine(UNREACHABLE_DATABASE, connect_args={"connect_timeout": 2})
    response = client_with_engine(engine).get("/health")
    assert response.status_code == 503
    assert response.json()["database"] == "unavailable"
    assert "secret" not in response.text


@pytest.mark.integration
def test_health_reports_postgis_and_schema(engine: Engine) -> None:
    response = client_with_engine(engine).get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["postgis"].startswith("3.")
    assert response.json()["schema_revision"] == latest_revision()
