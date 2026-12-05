"""Shared test fixtures.

Integration tests (marked 'integration') need PostGIS. They use the database from
MOVE_DATABASE_URL with '_test' appended to its name; that database is recreated for every
test run, so real data is never touched. Without MOVE_DATABASE_URL they are skipped.
"""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import Session

# Fixtures defined in helper modules, available to every test.
pytest_plugins = ["tests.web_helpers"]

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MAINTENANCE_DATABASE = "postgres"


def database_url_with_suffix(suffix: str) -> URL | None:
    """Return MOVE_DATABASE_URL with a suffix on the database name, or None if it is unset."""
    base_url = os.environ.get("MOVE_DATABASE_URL")
    if not base_url:
        return None
    url = make_url(base_url)
    return url.set(database=f"{url.database}{suffix}")


def recreate_database(url: URL) -> None:
    """Drop the database if it exists and create it empty."""
    maintenance_url = url.set(database=MAINTENANCE_DATABASE)
    engine = create_engine(maintenance_url, isolation_level="AUTOCOMMIT")
    with engine.connect() as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)'))
        connection.execute(text(f'CREATE DATABASE "{url.database}"'))
    engine.dispose()


def alembic_config(url: URL) -> Config:
    """Return an Alembic config that points at the given database."""
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    rendered_url = url.render_as_string(hide_password=False).replace("%", "%%")
    config.set_main_option("sqlalchemy.url", rendered_url)
    return config


def latest_revision() -> str:
    """Return the newest Alembic revision in migrations/."""
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    return ScriptDirectory.from_config(config).get_current_head()


def fresh_migrated_database(suffix: str) -> URL:
    """Create an empty database, migrate it to the latest revision and return its URL."""
    url = database_url_with_suffix(suffix)
    if url is None:
        pytest.skip("MOVE_DATABASE_URL is not set: integration tests need PostGIS")
    recreate_database(url)
    command.upgrade(alembic_config(url), "head")
    return url


@pytest.fixture(scope="session")
def migrated_url() -> URL:
    """URL of a test database with the full schema, created once per test run."""
    return fresh_migrated_database("_test")


@pytest.fixture(scope="session")
def engine(migrated_url: URL) -> Iterator[Engine]:
    """Engine for the test database."""
    test_engine = create_engine(migrated_url)
    yield test_engine
    test_engine.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    """A session whose changes are rolled back after the test."""
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as test_session:
            yield test_session
        transaction.rollback()
