"""Back-up and restore against a real PostGIS database, with the local pg_dump/pg_restore."""

import shutil
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import Engine, create_engine, select, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session

from move.backup import auto_restore
from move.backup.dump import make_backup
from move.backup.pg_tools import BackupError
from move.backup.restore import restore_database
from move.config import get_settings
from move.db.databases import drop_database, maintenance_engine
from move.db.models import Account
from move.db.queries.accounts import create_account
from move.db.queries.database_state import database_has_workouts, database_is_empty
from tests.conftest import (
    PROJECT_ROOT,
    alembic_config,
    database_url_with_suffix,
    latest_revision,
    recreate_database,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.usefixtures("configured"),
    pytest.mark.skipif(shutil.which("pg_dump") is None, reason="pg_dump is not installed"),
]
ALEMBIC_INI = PROJECT_ROOT / "alembic.ini"
NOW = datetime(2026, 12, 10, 2, 30, tzinfo=UTC)
OLDER_REVISION = "0007"


@pytest.fixture
def backup_url() -> Iterator[URL]:
    """An empty database of its own; it and its restore copies are dropped afterwards."""
    url = database_url_with_suffix("_backup")
    if url is None:
        pytest.skip("MOVE_DATABASE_URL is not set: integration tests need PostGIS")
    recreate_database(url)
    yield url
    engine = maintenance_engine(url)
    for suffix in ("", "_restore", "_previous"):
        drop_database(engine, f"{url.database}{suffix}")
    engine.dispose()


def rendered(url: URL) -> str:
    """The URL as text, password included (as in MOVE_DATABASE_URL)."""
    return url.render_as_string(hide_password=False)


def account_names(url: URL) -> list[str]:
    """Names of the accounts stored in the database."""
    engine = create_engine(url)
    with Session(engine) as session:
        names = list(session.scalars(select(Account.display_name)))
    engine.dispose()
    return names


def add_account(url: URL, name: str) -> None:
    """Store an account and commit it."""
    engine = create_engine(url)
    with Session(engine) as session:
        create_account(session, name, "fake-key")
        session.commit()
    engine.dispose()


def migrated(url: URL, revision: str = "head") -> URL:
    """Bring the database to the given schema revision."""
    command.upgrade(alembic_config(url), revision)
    return url


def database_names(url: URL) -> set[str]:
    """Names of all databases on the server."""
    engine = maintenance_engine(url)
    with engine.connect() as connection:
        names = set(connection.scalars(text("SELECT datname FROM pg_database")))
    engine.dispose()
    return names


def test_restore_brings_back_the_state_of_the_back_up(backup_url, tmp_path) -> None:
    add_account(migrated(backup_url), "Voor de back-up")
    backup = make_backup(rendered(backup_url), tmp_path, NOW)
    add_account(backup_url, "Na de back-up")
    restore_database(rendered(backup_url), backup.path, ALEMBIC_INI)
    assert account_names(backup_url) == ["Voor de back-up"]
    names = database_names(backup_url)
    assert backup_url.database in names
    assert not {f"{backup_url.database}_restore", f"{backup_url.database}_previous"} & names


def test_failed_restore_leaves_the_live_database_alone(backup_url, tmp_path) -> None:
    add_account(migrated(backup_url), "Blijft staan")
    damaged = tmp_path / "move-20261210-023000.dump"
    damaged.write_bytes(b"this is not a dump")
    with pytest.raises(BackupError, match="pg_restore failed"):
        restore_database(rendered(backup_url), damaged, ALEMBIC_INI)
    assert account_names(backup_url) == ["Blijft staan"]
    assert f"{backup_url.database}_restore" not in database_names(backup_url)


def test_back_up_of_an_older_version_gets_the_current_schema(backup_url, tmp_path) -> None:
    backup = make_backup(rendered(migrated(backup_url, OLDER_REVISION)), tmp_path, NOW)
    restore_database(rendered(backup_url), backup.path, ALEMBIC_INI)
    engine = create_engine(backup_url)
    with engine.connect() as connection:
        version = connection.scalar(text("SELECT version_num FROM alembic_version"))
    engine.dispose()
    assert version == latest_revision()


def check_state(url: URL) -> tuple[bool, bool]:
    """Whether the database is empty and whether it holds workouts."""
    engine: Engine = create_engine(url)
    state = (database_is_empty(engine), database_has_workouts(engine))
    engine.dispose()
    return state


def test_new_database_is_empty_and_migrated_one_is_not(backup_url) -> None:
    assert check_state(backup_url) == (True, False)
    assert check_state(migrated(backup_url)) == (False, False)


def run_auto_restore(monkeypatch: pytest.MonkeyPatch, url: URL, backup_dir: Path) -> None:
    """Run the start-up step with automatic restore switched on."""
    monkeypatch.setenv("MOVE_AUTO_RESTORE", "true")
    monkeypatch.setenv("MOVE_DATABASE_URL", rendered(url))
    monkeypatch.setenv("MOVE_BACKUP_DIR", str(backup_dir))
    get_settings.cache_clear()
    auto_restore.main()
    get_settings.cache_clear()


def test_auto_restore_fills_an_empty_database(backup_url, tmp_path, monkeypatch) -> None:
    add_account(migrated(backup_url), "Uit de back-up")
    make_backup(rendered(backup_url), tmp_path, NOW)
    recreate_database(backup_url)
    run_auto_restore(monkeypatch, backup_url, tmp_path)
    assert account_names(backup_url) == ["Uit de back-up"]


def test_auto_restore_never_touches_a_database_with_tables(backup_url, tmp_path, monkeypatch):
    add_account(migrated(backup_url), "Oud")
    make_backup(rendered(backup_url), tmp_path, NOW)
    add_account(backup_url, "Nieuw")
    run_auto_restore(monkeypatch, backup_url, tmp_path)
    assert sorted(account_names(backup_url)) == ["Nieuw", "Oud"]
