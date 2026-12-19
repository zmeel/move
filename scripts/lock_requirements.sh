#!/bin/sh
# Resolve the newest versions that pyproject.toml allows, in the same Python image as the
# Dockerfile, and write two lists:
#   requirements.lock      what the running image installs (no test tools);
#   requirements-dev.lock  the extra test and lint tools, on top of requirements.lock.
# The test tools are resolved with requirements.lock as constraint, so both lists agree.
# Then rebuild with `docker compose up -d --build` and commit both files.
set -eu
cd "$(dirname "$0")/.."
image=$(sed -n 's/^FROM \(python:[^ ]*\).*/\1/p' Dockerfile | head -n 1)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
docker run --rm -v "$PWD":/src:ro -v "$work":/out "$image" sh -c '
    pip_install="pip install --quiet --root-user-action=ignore --disable-pip-version-check"
    cp -r /src /tmp/move && cd /tmp/move &&
    $pip_install . && pip freeze --exclude move > /out/runtime &&
    $pip_install -c /out/runtime ".[dev]" && pip freeze --exclude move > /out/all'
{
    echo '# Exact versions of every package in the running image, resolved from pyproject.toml.'
    echo '# Do not edit by hand: refresh with scripts/lock_requirements.sh (see README).'
    cat "$work/runtime"
} > requirements.lock
{
    echo '# Exact versions of the extra packages for tests and linting (the test container and'
    echo '# development without Docker), on top of requirements.lock.'
    echo '# Do not edit by hand: refresh with scripts/lock_requirements.sh (see README).'
    echo '-r requirements.lock'
    grep -vxFf "$work/runtime" "$work/all"
} > requirements-dev.lock
echo "requirements.lock: $(grep -vc '^#' requirements.lock) pakketten," \
    "requirements-dev.lock: $(grep -vc '^[#-]' requirements-dev.lock) extra."
