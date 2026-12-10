"""When a step of a restore fails: the live name always has a database, older back-ups next."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from move.backup import auto_restore
from move.backup.files import Backup
from move.backup.pg_tools import BackupError
from move.config import Settings
from move.db import databases


def test_a_failed_second_rename_puts_the_live_database_back(monkeypatch) -> None:
    calls: list[tuple] = []

    def rename(_connection, old: str, new: str) -> None:
        calls.append(("rename", old, new))
        if old == "move_restore":
            raise RuntimeError("still in use")

    monkeypatch.setattr(databases, "rename_database", rename)
    monkeypatch.setattr(databases, "drop_database", lambda *_args: calls.append(("drop",)))
    monkeypatch.setattr(databases, "set_connections_allowed", lambda *args: calls.append(args[1:]))
    engine = FakeEngine()
    with pytest.raises(RuntimeError):
        databases.swap_in_database(engine, "move", "move_restore")
    assert calls[-2:] == [("rename", "move_previous", "move"), ("move", True)]


class FakeEngine:
    """An engine whose connection does nothing."""

    def connect(self) -> "FakeEngine":
        return self

    def __enter__(self) -> "FakeEngine":
        return self

    def __exit__(self, *_exc) -> None:
        return None


def test_automatic_restore_tries_the_next_older_back_up(tmp_path: Path, monkeypatch) -> None:
    backups = [Backup(tmp_path / f"{name}.dump", datetime(2026, 12, day, tzinfo=UTC), 1)
               for name, day in (("nieuw", 9), ("oud", 8))]  # fmt: skip
    tried: list[str] = []

    def restore(_url: str, path: Path) -> None:
        tried.append(path.stem)
        if path.stem == "nieuw":
            raise BackupError("pg_restore failed: broken file")

    monkeypatch.setattr(auto_restore, "restore_database", restore)
    auto_restore.restore_first_that_works(Settings(_env_file=None), backups)
    assert tried == ["nieuw", "oud"]


def test_automatic_restore_fails_when_no_back_up_works(monkeypatch, tmp_path: Path) -> None:
    def restore(_url: str, _path: Path) -> None:
        raise BackupError("pg_restore failed")

    monkeypatch.setattr(auto_restore, "restore_database", restore)
    backup = Backup(tmp_path / "enige.dump", datetime(2026, 12, 9, tzinfo=UTC), 1)
    with pytest.raises(BackupError):
        auto_restore.restore_first_that_works(Settings(_env_file=None), [backup])
