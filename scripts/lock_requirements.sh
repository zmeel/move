#!/bin/sh
# Resolve the newest versions that pyproject.toml allows, in the same Python image as the
# Dockerfile, and write them to requirements.lock. Run it to update the packages; then
# rebuild with `docker compose up -d --build` and commit requirements.lock.
set -eu
cd "$(dirname "$0")/.."
header='# Exact versions of every package in the image, resolved from pyproject.toml.
# Do not edit by hand: refresh with scripts/lock_requirements.sh (see README).'
image=$(sed -n 's/^FROM \(python:[^ ]*\).*/\1/p' Dockerfile | head -n 1)
docker run --rm -v "$PWD":/src:ro "$image" sh -c '
    cp -r /src /tmp/move && cd /tmp/move &&
    pip install --quiet --root-user-action=ignore --disable-pip-version-check ".[dev]" &&
    pip freeze --exclude move' > requirements.lock.new
{ echo "$header"; cat requirements.lock.new; } > requirements.lock
rm requirements.lock.new
echo "requirements.lock bijgewerkt: $(grep -vc '^#' requirements.lock) pakketten."
