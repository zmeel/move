#!/bin/sh
# Resolve the packages of pyproject.toml in the same Python image as the Dockerfile, and write
# three lists with exact versions and the SHA-256 hash of every allowed file:
#   requirements.lock        what the running image installs (no test tools);
#   requirements-dev.lock    the extra test and lint tools, on top of requirements.lock;
#   requirements-build.lock  the build backend of [build-system] (setuptools), only to build
#                            Move itself; the image removes it again after the build.
# pip installs them with --require-hashes, so a file that differs from the one locked here is
# refused. uv makes the lists; it only runs in the throwaway container below.
#
#   scripts/lock_requirements.sh          newest versions pyproject.toml allows
#   scripts/lock_requirements.sh --keep   keep the current versions (new packages and hashes only)
#
# Then rebuild with `docker compose up -d --build` and commit the three files.
set -eu
cd "$(dirname "$0")/.."
UV_VERSION=0.14.0
image=$(sed -n 's/^FROM \(python:[^ ]*\).*/\1/p' Dockerfile | head -n 1)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
keep=""
if [ "${1:-}" = "--keep" ]; then
    keep="-c /out/current"
    cat requirements.lock requirements-dev.lock requirements-build.lock 2>/dev/null \
        | sed -n 's/^\([A-Za-z0-9][^ ;]*==[^ ;\\]*\).*/\1/p' > "$work/current"
fi
docker run --rm -v "$PWD":/src:ro -v "$work":/out -e KEEP="$keep" -e UV_VERSION="$UV_VERSION" \
    "$image" sh -c '
    set -eu
    pip install --quiet --root-user-action=ignore --disable-pip-version-check "uv==$UV_VERSION"
    cp -r /src /tmp/move && cd /tmp/move
    compile="uv pip compile pyproject.toml --quiet --no-header"
    $compile $KEEP -o /out/pins
    $compile $KEEP -c /out/pins --generate-hashes -o /out/runtime
    skip=$(sed -n "s/^\([A-Za-z0-9][A-Za-z0-9._-]*\)==.*/--no-emit-package \1/p" /out/pins)
    $compile $KEEP -c /out/pins --extra dev --generate-hashes $skip -o /out/dev
    python - > /tmp/build.in <<EOF
import tomllib
with open("pyproject.toml", "rb") as pyproject:
    print("\\n".join(tomllib.load(pyproject)["build-system"]["requires"]))
EOF
    uv pip compile /tmp/build.in --quiet --no-header $KEEP --generate-hashes -o /out/build'
# The "# via" notes name the temporary constraint files too; leave those out.
without_constraints() { sed '/^ *# *-c \/out\//d' "$1"; }
{
    echo '# Exact versions and hashes of every package in the running image, from pyproject.toml.'
    echo '# Do not edit by hand: refresh with scripts/lock_requirements.sh (see README).'
    without_constraints "$work/runtime"
} > requirements.lock
{
    echo '# Exact versions and hashes of the extra packages for tests and linting (the test'
    echo '# container and development without Docker), on top of requirements.lock.'
    echo '# Do not edit by hand: refresh with scripts/lock_requirements.sh (see README).'
    echo '-r requirements.lock'
    without_constraints "$work/dev"
} > requirements-dev.lock
{
    echo '# Exact versions and hashes of the build backend of pyproject.toml ([build-system]),'
    echo '# only to build Move itself with --no-build-isolation; not part of the running image.'
    echo '# Do not edit by hand: refresh with scripts/lock_requirements.sh (see README).'
    without_constraints "$work/build" | sed 's|-r /tmp/build.in|pyproject.toml [build-system]|'
} > requirements-build.lock
count() { grep -c '^[A-Za-z0-9]' "$1"; }
echo "requirements.lock: $(count requirements.lock) pakketten," \
    "requirements-dev.lock: $(count requirements-dev.lock) extra," \
    "requirements-build.lock: $(count requirements-build.lock) om te bouwen."
