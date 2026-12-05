"""Enforce the project rule: no function or method is longer than 20 lines.

A function is counted from its ``def`` line up to and including its last line,
so docstrings, comments and blank lines count too. Decorators do not count.
"""

import ast
from pathlib import Path

MAX_FUNCTION_LINES = 20
PROJECT_ROOT = Path(__file__).resolve().parent.parent
CHECKED_DIRECTORIES = ("move", "scripts", "tests", "migrations")
FUNCTION_TYPES = (ast.FunctionDef, ast.AsyncFunctionDef)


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
