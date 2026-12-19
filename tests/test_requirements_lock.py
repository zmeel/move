"""The lock files pin every package of pyproject.toml at a version it allows, and keep the
test tools out of the running image.

The image installs requirements.lock and the test image requirements-dev.lock on top of it,
so a dependency added to pyproject.toml without refreshing the lock files would be missing.
"""

import tomllib
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RUNTIME_LOCK = "requirements.lock"
DEV_LOCK = "requirements-dev.lock"
INCLUDE_RUNTIME = f"-r {RUNTIME_LOCK}"


def lock_lines(file_name: str) -> list[str]:
    """The lines of a lock file without comments and blank lines."""
    lines = (raw_line.strip() for raw_line in (PROJECT_ROOT / file_name).read_text().splitlines())
    return [line for line in lines if line and not line.startswith("#")]


def read_locked_versions(file_name: str) -> dict[str, str]:
    """Return the pinned version of each package in a lock file, by canonical name."""
    locked: dict[str, str] = {}
    for line in lock_lines(file_name):
        if line == INCLUDE_RUNTIME:
            continue
        name, separator, version = line.partition("==")
        assert separator, f"not pinned with ==: {line}"
        locked[canonicalize_name(name)] = version
    return locked


def project_requirements(group: str | None) -> list[Requirement]:
    """The dependencies of pyproject.toml, or those of an optional group such as 'dev'."""
    project = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text())["project"]
    texts = project["dependencies"] if group is None else project["optional-dependencies"][group]
    return [Requirement(text) for text in texts]


def assert_locked(requirements: list[Requirement], locked: dict[str, str], file_name: str) -> None:
    """Every requirement has a pinned version that satisfies it."""
    for requirement in requirements:
        version = locked.get(canonicalize_name(requirement.name))
        assert version is not None, f"{requirement.name} is missing from {file_name}"
        assert requirement.specifier.contains(version, prereleases=True), (
            f"{requirement.name}=={version} does not satisfy {requirement}"
        )


def test_the_running_image_has_every_dependency_and_no_test_tools() -> None:
    locked = read_locked_versions(RUNTIME_LOCK)
    assert_locked(project_requirements(None), locked, RUNTIME_LOCK)
    for requirement in project_requirements("dev"):
        assert canonicalize_name(requirement.name) not in locked, requirement.name


def test_the_test_tools_are_locked_on_top_of_the_running_image() -> None:
    assert lock_lines(DEV_LOCK)[0] == INCLUDE_RUNTIME
    dev_locked = read_locked_versions(DEV_LOCK)
    assert_locked(project_requirements("dev"), dev_locked, DEV_LOCK)
    assert not dev_locked.keys() & read_locked_versions(RUNTIME_LOCK).keys()  # no two versions


def test_the_project_itself_is_not_locked() -> None:
    assert "move" not in read_locked_versions(RUNTIME_LOCK) | read_locked_versions(DEV_LOCK)
