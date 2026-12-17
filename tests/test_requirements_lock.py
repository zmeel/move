"""requirements.lock pins every package of pyproject.toml, at a version it allows.

The image installs requirements.lock, so a dependency added to pyproject.toml without
refreshing the lock file would be missing at run time.
"""

import tomllib
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def read_locked_versions() -> dict[str, str]:
    """Return the pinned version of each package in requirements.lock, by canonical name."""
    locked: dict[str, str] = {}
    for raw_line in (PROJECT_ROOT / "requirements.lock").read_text().splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        name, separator, version = line.partition("==")
        assert separator, f"not pinned with ==: {line}"
        locked[canonicalize_name(name)] = version
    return locked


def read_project_requirements() -> list[Requirement]:
    """Return the dependencies and the development dependencies of pyproject.toml."""
    project = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text())["project"]
    texts = project["dependencies"] + project["optional-dependencies"]["dev"]
    return [Requirement(text) for text in texts]


def test_every_requirement_is_locked_at_an_allowed_version() -> None:
    locked = read_locked_versions()
    for requirement in read_project_requirements():
        version = locked.get(canonicalize_name(requirement.name))
        assert version is not None, f"{requirement.name} is missing from requirements.lock"
        assert requirement.specifier.contains(version, prereleases=True), (
            f"{requirement.name}=={version} does not satisfy {requirement}"
        )


def test_the_project_itself_is_not_locked() -> None:
    assert "move" not in read_locked_versions()
