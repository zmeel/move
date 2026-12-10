"""Store original files from Sports Tracker unchanged: rawdata/<account_id>/<workoutKey>.<ext>.

With these files every workout can be imported again without asking the API.
"""

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class StoredFile:
    """Where a raw file was written, relative to the rawdata folder, with its checksum."""

    relative_path: str
    sha256: str
    size_bytes: int


def raw_file_path(account_id: int, workout_key: str, extension: str) -> Path:
    """Return the path of a raw file relative to the rawdata folder."""
    return Path(str(account_id)) / f"{workout_key}.{extension}"


def sync_directory(directory: Path) -> None:
    """Flush the directory entry, so a rename survives a power cut."""
    descriptor = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def write_atomically(path: Path, content: bytes) -> None:
    """Write via a flushed temporary file, so a crash never leaves half a file behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_name(f".{path.name}.partial")
    with temporary_path.open("wb") as file:
        file.write(content)
        file.flush()
        os.fsync(file.fileno())
    os.replace(temporary_path, path)
    sync_directory(path.parent)


def store_raw_file(
    rawdata_dir: Path, account_id: int, workout_key: str, content: bytes, extension: str = "fit"
) -> StoredFile:
    """Write the file unchanged and return its location, SHA-256 and size."""
    relative_path = raw_file_path(account_id, workout_key, extension)
    write_atomically(rawdata_dir / relative_path, content)
    checksum = hashlib.sha256(content).hexdigest()
    return StoredFile(relative_path.as_posix(), checksum, len(content))
