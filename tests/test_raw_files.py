"""Raw files are written whole and flushed to disk, file and folder."""

import hashlib
import os
from pathlib import Path

import pytest

from move.importer import raw_files
from move.importer.raw_files import store_raw_file


def test_a_raw_file_is_stored_unchanged_without_leftovers(tmp_path: Path) -> None:
    stored = store_raw_file(tmp_path, 7, "abc123", b"FIT-content")
    assert stored.relative_path == "7/abc123.fit"
    assert (tmp_path / stored.relative_path).read_bytes() == b"FIT-content"
    assert stored.sha256 == hashlib.sha256(b"FIT-content").hexdigest()
    assert [path.name for path in (tmp_path / "7").iterdir()] == ["abc123.fit"]


def test_the_file_and_its_folder_are_flushed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    flushed: list[int] = []
    real_fsync = os.fsync

    def counting_fsync(descriptor: int) -> None:
        flushed.append(descriptor)
        real_fsync(descriptor)

    monkeypatch.setattr(raw_files.os, "fsync", counting_fsync)
    store_raw_file(tmp_path, 7, "abc123", b"x")
    assert len(flushed) == 2  # the temporary file, then the folder after the rename
