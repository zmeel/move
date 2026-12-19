"""The lock files pin every package of pyproject.toml at a version it allows, with hashes, and
keep the test tools out of the running image. The build backend is locked too.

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
BUILD_LOCK = "requirements-build.lock"
LOCK_FILES = (RUNTIME_LOCK, DEV_LOCK, BUILD_LOCK)
CHECKED_INSTALLS = ("--require-hashes -r ", "--no-deps --no-build-isolation ")
INCLUDE_RUNTIME = f"-r {RUNTIME_LOCK}"
HASH_OPTION = "--hash=sha256:"


def lock_lines(file_name: str) -> list[str]:
    """The lines of a lock file without comments and blank lines."""
    lines = (raw_line.strip() for raw_line in (PROJECT_ROOT / file_name).read_text().splitlines())
    return [line for line in lines if line and not line.startswith("#")]


def read_locked_packages(file_name: str) -> dict[str, tuple[str, int]]:
    """Per package (canonical name): its pinned version and how many hashes follow it."""
    locked: dict[str, tuple[str, int]] = {}
    name = ""
    for line in lock_lines(file_name):
        if line.startswith(HASH_OPTION):
            version, hash_count = locked[name]
            locked[name] = (version, hash_count + 1)
        elif line != INCLUDE_RUNTIME:
            requirement = line.removesuffix("\\").split(";")[0].strip()
            raw_name, separator, version = requirement.partition("==")
            assert separator, f"not pinned with ==: {line}"
            name = canonicalize_name(raw_name)
            locked[name] = (version, 0)
    return locked


def read_locked_versions(file_name: str) -> dict[str, str]:
    """Return the pinned version of each package in a lock file, by canonical name."""
    return {name: version for name, (version, _) in read_locked_packages(file_name).items()}


def read_pyproject() -> dict:
    """The parsed pyproject.toml."""
    return tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text())


def project_requirements(group: str | None) -> list[Requirement]:
    """The dependencies of pyproject.toml, or those of an optional group such as 'dev'."""
    project = read_pyproject()["project"]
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


def test_every_locked_package_has_a_hash() -> None:
    for file_name in LOCK_FILES:
        for name, (_, hash_count) in read_locked_packages(file_name).items():
            assert hash_count > 0, f"{name} in {file_name} has no --hash"


def test_the_build_backend_is_locked_apart_from_the_running_image() -> None:
    build_requirements = [
        Requirement(text) for text in read_pyproject()["build-system"]["requires"]
    ]
    assert_locked(build_requirements, read_locked_versions(BUILD_LOCK), BUILD_LOCK)
    in_images = read_locked_versions(RUNTIME_LOCK) | read_locked_versions(DEV_LOCK)
    for requirement in build_requirements:
        assert canonicalize_name(requirement.name) not in in_images, requirement.name


def test_the_dockerfile_installs_nothing_unchecked() -> None:
    dockerfile = (PROJECT_ROOT / "Dockerfile").read_text()
    installs = dockerfile.split("pip install ")[1:]
    assert len(installs) == len(LOCK_FILES) + 1  # three lock files and Move itself
    for install in installs:
        assert install.startswith(CHECKED_INSTALLS), install.splitlines()[0]
