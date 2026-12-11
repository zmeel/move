"""Enforce the project rule: no function or method is longer than 20 lines.

A function is counted from its ``def`` line up to and including its last line,
so docstrings, comments and blank lines count too. Decorators do not count.

JavaScript (our own files, not the vendored libraries) is checked per top-level block:
a line at column 0 that opens a function and ends with '{', up to the next line that
starts with '}' at column 0. Our JavaScript is written in that style.
"""

import ast
import re
from pathlib import Path

MAX_FUNCTION_LINES = 20
PROJECT_ROOT = Path(__file__).resolve().parent.parent
CHECKED_DIRECTORIES = ("move", "scripts", "tests", "migrations")
FUNCTION_TYPES = (ast.FunctionDef, ast.AsyncFunctionDef)
JAVASCRIPT_DIRECTORY = PROJECT_ROOT / "move" / "web" / "static" / "js"
JS_FUNCTION_START = re.compile(r"^(?=\S).*(function\b|=>).*\{$")  # (?=\S): column 0


def find_python_files() -> list[Path]:
    """Return every Python file in the checked directories."""
    files: list[Path] = []
    for directory in CHECKED_DIRECTORIES:
        files.extend(sorted((PROJECT_ROOT / directory).rglob("*.py")))
    return files


def function_length(node: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    """Return the number of lines from the def line to the last line of the function."""
    return node.end_lineno - node.lineno + 1


def find_long_functions(path: Path) -> list[str]:
    """Return a readable description of every function in the file that is too long."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    too_long = []
    for node in ast.walk(tree):
        if isinstance(node, FUNCTION_TYPES) and function_length(node) > MAX_FUNCTION_LINES:
            location = f"{path.relative_to(PROJECT_ROOT)}:{node.lineno}"
            too_long.append(f"{location} {node.name}() is {function_length(node)} lines")
    return too_long


def test_python_files_are_found() -> None:
    """Guard against the length check silently passing because it found nothing."""
    assert find_python_files(), "No Python files found to check"


def test_no_function_is_longer_than_twenty_lines() -> None:
    """Every function and method in the project has at most 20 lines."""
    violations = [line for path in find_python_files() for line in find_long_functions(path)]
    assert not violations, "Functions longer than 20 lines:\n" + "\n".join(violations)


def find_long_javascript_functions(path: Path) -> list[str]:
    """Return every top-level JavaScript function in the file that is too long."""
    too_long, start = [], None
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if start is None and JS_FUNCTION_START.match(line):
            start = number
        elif start is not None and line.startswith("}"):
            if number - start + 1 > MAX_FUNCTION_LINES:
                too_long.append(
                    f"{path.relative_to(PROJECT_ROOT)}:{start} is {number - start + 1} lines"
                )
            start = None
    return too_long


def test_no_javascript_function_is_longer_than_twenty_lines() -> None:
    """Our own JavaScript follows the same rule."""
    files = sorted(JAVASCRIPT_DIRECTORY.glob("*.js"))
    assert files, "No JavaScript files found to check"
    violations = [line for path in files for line in find_long_javascript_functions(path)]
    assert not violations, "JavaScript functions longer than 20 lines:\n" + "\n".join(violations)


def test_javascript_check_finds_a_long_function(tmp_path: Path, monkeypatch) -> None:
    """Guard against the JavaScript check never matching anything."""
    monkeypatch.setattr("tests.test_function_length.PROJECT_ROOT", tmp_path)
    body = "\n".join(f"  step{index}();" for index in range(MAX_FUNCTION_LINES))
    script = tmp_path / "long.js"
    for header in ("function tooLong() {", "async function tooLong() {", "const tooLong = () => {"):
        script.write_text(f"{header}\n{body}\n}}\n", encoding="utf-8")
        assert find_long_javascript_functions(script) == ["long.js:1 is 22 lines"], header
