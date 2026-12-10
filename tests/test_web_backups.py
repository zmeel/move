"""The back-up section of the settings page and the restore request."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from move.backup.files import backup_name
from move.backup.status import FAILED, REQUESTED, RUNNING, RestoreStatus, read_status, write_status
from move.config import get_settings
from tests.web_helpers import client_for, csrf_from, log_in

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("configured")]


@pytest.fixture
def backup_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A back-up folder in a temporary directory."""
    monkeypatch.setenv("MOVE_BACKUP_DIR", str(tmp_path))
    get_settings.cache_clear()
    return tmp_path


@pytest.fixture
def client(session, backup_dir) -> TestClient:
    """A client logged in as the admin."""
    test_client = client_for(session)
    log_in(test_client)
    return test_client


def add_backup(directory: Path, hours_ago: float) -> str:
    """Put a back-up file made the given number of hours ago in the folder."""
    name = backup_name(datetime.now(UTC) - timedelta(hours=hours_ago))
    (directory / name).write_bytes(b"x" * 2048)
    return name


def request_restore(client: TestClient, name: str):
    """Submit the restore form for a back-up."""
    form = {"backup": name, "csrf_token": csrf_from(client, "/settings")}
    return client.post("/settings/backups/restore", data=form, follow_redirects=False)


def test_page_lists_back_ups_with_a_restore_button(client, backup_dir) -> None:
    name = add_backup(backup_dir, 2)
    page = client.get("/settings").text
    assert name in page
    assert "Terugzetten" in page
    assert "ouder dan 36 uur" not in page


def test_page_warns_when_the_newest_back_up_is_too_old(client, backup_dir) -> None:
    assert "nog geen back-up" in client.get("/settings").text
    add_backup(backup_dir, 37)
    assert "ouder dan 36 uur" in client.get("/settings").text


def test_restore_request_is_stored_for_the_worker(client, backup_dir) -> None:
    name = add_backup(backup_dir, 2)
    response = request_restore(client, name)
    assert response.headers["location"] == "/settings#backups"
    status = read_status(backup_dir)
    assert (status.state, status.backup_name) == (REQUESTED, name)
    assert "zet de back-up zo terug" in client.get("/settings").text


def test_unknown_back_up_is_refused(client, backup_dir) -> None:
    request_restore(client, "../../etc/passwd")
    assert read_status(backup_dir) is None


def test_second_restore_is_refused_while_one_runs(client, backup_dir) -> None:
    name = add_backup(backup_dir, 2)
    write_status(backup_dir, RestoreStatus(RUNNING, "other.dump", datetime.now(UTC)))
    request_restore(client, name)
    assert read_status(backup_dir).backup_name == "other.dump"


def test_failed_restore_shows_its_message(client, backup_dir) -> None:
    write_status(backup_dir, RestoreStatus(FAILED, "x.dump", datetime.now(UTC), "schijf vol"))
    page = client.get("/settings").text
    assert "Terugzetten mislukt." in page
    assert "schijf vol" in page
