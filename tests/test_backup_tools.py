"""pg_dump and pg_restore commands: the password never appears on the command line."""

from pathlib import Path

import pytest

from move.backup.pg_tools import (
    BackupError,
    DatabaseTarget,
    dump_command,
    restore_command,
    run_tool,
    target_from_url,
)

URL = "postgresql+psycopg://move:secret-word@db:5433/move"


def test_target_reads_the_url_and_hides_the_password() -> None:
    target = target_from_url(URL, database="move_restore")
    assert (target.host, target.port, target.username) == ("db", 5433, "move")
    assert target.database == "move_restore"
    assert target.password == "secret-word"
    assert "secret-word" not in repr(target)


def test_commands_never_contain_the_password() -> None:
    target = target_from_url(URL)
    for command in (dump_command(target, Path("a.dump")), restore_command(target, Path("a.dump"))):
        assert not any("secret-word" in argument for argument in command)
        assert "--dbname=move" in command


def test_restore_stops_at_the_first_error_and_ignores_owners() -> None:
    command = restore_command(target_from_url(URL), Path("b.dump"))
    assert command[0] == "pg_restore"
    assert {"--exit-on-error", "--no-owner", "--no-privileges"} <= set(command)
    assert command[-1] == "b.dump"


def test_failing_tool_raises_with_its_error_output(tmp_path: Path) -> None:
    target = DatabaseTarget("localhost", 5432, "move", "move", password="secret-word")
    script = tmp_path / "fails.sh"
    script.write_text('#!/bin/sh\necho "could not connect" >&2\nexit 1\n')
    script.chmod(0o755)
    with pytest.raises(BackupError, match="could not connect"):
        run_tool([str(script)], target)


def test_missing_tool_is_reported_by_name() -> None:
    target = DatabaseTarget("localhost", 5432, "move", "move")
    with pytest.raises(BackupError, match="not-a-real-tool is not installed"):
        run_tool(["not-a-real-tool"], target)


def test_password_reaches_the_tool_through_the_environment(tmp_path: Path) -> None:
    target = DatabaseTarget("localhost", 5432, "move", "move", password="secret-word")
    output = tmp_path / "password.txt"
    script = tmp_path / "writes.sh"
    script.write_text(f'#!/bin/sh\nprintf "%s" "$PGPASSWORD" > {output}\n')
    script.chmod(0o755)
    run_tool([str(script)], target)
    assert output.read_text() == "secret-word"
