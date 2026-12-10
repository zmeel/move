"""A new back-up can only be read by its owner."""

import stat
from datetime import UTC, datetime
from pathlib import Path

import pytest

from move.backup import dump
from move.backup.dump import BACKUP_FILE_MODE, make_backup

DATABASE_URL = "postgresql+psycopg://move:secret@db:5432/move"


def fake_pg_dump(command: list[str], _target: object) -> None:
    """Write a few bytes to the --file of the command, as pg_dump would."""
    output = next(part for part in command if part.startswith("--file="))
    with open(output.removeprefix("--file="), "wb") as file:
        file.write(b"PGDMP")


def test_a_back_up_is_readable_by_its_owner_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(dump, "run_tool", fake_pg_dump)
    backup = make_backup(DATABASE_URL, tmp_path, datetime(2026, 12, 10, 3, 30, tzinfo=UTC))
    assert stat.S_IMODE(backup.path.stat().st_mode) == BACKUP_FILE_MODE
    assert backup.path.read_bytes() == b"PGDMP"
