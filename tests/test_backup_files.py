"""Back-up names, listing, retention and the 03:30 schedule."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from move.backup.files import (
    Backup,
    backup_due,
    backup_name,
    backups_to_delete,
    creation_time,
    find_backup,
    latest_backup_moment,
    list_backups,
    partial_files,
)

AMSTERDAM = ZoneInfo("Europe/Amsterdam")
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def backup_at(hours_ago: float) -> Backup:
    """A back-up made the given number of hours before NOW."""
    created_at = NOW - timedelta(hours=hours_ago)
    return Backup(Path(backup_name(created_at)), created_at, 1)


def test_name_holds_the_utc_creation_time() -> None:
    moment = datetime(2026, 12, 10, 3, 30, 5, tzinfo=AMSTERDAM)
    assert backup_name(moment) == "move-20261210-023005.dump"
    assert creation_time("move-20261210-023005.dump") == moment


def test_other_files_are_not_back_ups() -> None:
    for name in ("move-20261210-023005.dump.partial", "restore-status.json", "../x.dump"):
        assert creation_time(name) is None


def test_listing_skips_unfinished_dumps_and_sorts_newest_first(tmp_path: Path) -> None:
    for name in ("move-20261208-023000.dump", "move-20261209-023000.dump", "notes.txt"):
        (tmp_path / name).write_bytes(b"x")
    (tmp_path / "move-20261210-023000.dump.partial").write_bytes(b"x")
    names = [backup.name for backup in list_backups(tmp_path)]
    assert names == ["move-20261209-023000.dump", "move-20261208-023000.dump"]
    assert [path.name for path in partial_files(tmp_path)] == ["move-20261210-023000.dump.partial"]


def test_absent_folder_has_no_back_ups(tmp_path: Path) -> None:
    assert list_backups(tmp_path / "missing") == []
    assert find_backup(tmp_path, "../etc/passwd") is None


def test_back_ups_older_than_two_days_are_deleted() -> None:
    backups = [backup_at(1), backup_at(25), backup_at(49), backup_at(73)]
    assert backups_to_delete(backups, NOW) == backups[2:]


def test_the_two_newest_are_kept_however_old() -> None:
    backups = [backup_at(100), backup_at(200), backup_at(300)]
    assert backups_to_delete(backups, NOW) == [backups[2]]


def test_latest_moment_is_today_after_half_past_three() -> None:
    now = datetime(2026, 12, 10, 3, 31, tzinfo=AMSTERDAM)
    assert latest_backup_moment(now, AMSTERDAM) == datetime(2026, 12, 10, 3, 30, tzinfo=AMSTERDAM)


def test_latest_moment_is_yesterday_before_half_past_three() -> None:
    now = datetime(2026, 12, 10, 3, 29, tzinfo=AMSTERDAM)
    assert latest_backup_moment(now, AMSTERDAM) == datetime(2026, 12, 9, 3, 30, tzinfo=AMSTERDAM)


def test_latest_moment_on_the_night_summer_time_starts() -> None:
    # 29 March 2026: 02:00 becomes 03:00, so 03:30 is 01:30 UTC instead of 02:30.
    now = datetime(2026, 3, 29, 2, 0, tzinfo=UTC)
    assert latest_backup_moment(now, AMSTERDAM) == datetime(2026, 3, 29, 1, 30, tzinfo=UTC)


def test_back_up_is_due_after_half_past_three_without_one_since() -> None:
    made_last_night = datetime(2026, 12, 10, 2, 30, 10, tzinfo=UTC)  # 03:30:10 local time
    made_the_night_before = made_last_night - timedelta(days=1)
    assert backup_due(None, NOW, AMSTERDAM)
    assert backup_due(made_the_night_before, NOW, AMSTERDAM)  # the worker was off at 03:30
    assert not backup_due(made_last_night, NOW, AMSTERDAM)
