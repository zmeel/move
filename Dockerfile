# Move: one image for both the web app and the background worker (stage 'app', the default),
# and a test image with pytest and ruff on top of it (stage 'test', only for
# `docker compose run --rm test`). The running image holds no test tools.
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# pg_dump and pg_restore for the nightly back-up. Their major version must match the
# PostgreSQL server (postgis/postgis:16-...), so they come from the PostgreSQL apt repository:
# Debian's own client is a different version.
ARG POSTGRES_MAJOR=16
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl \
    && install -d /usr/share/postgresql-common/pgdg \
    && curl -fsSL -o /usr/share/postgresql-common/pgdg/apt.postgresql.org.asc \
        https://www.postgresql.org/media/keys/ACCC4CF8.asc \
    && . /etc/os-release \
    && echo "deb [signed-by=/usr/share/postgresql-common/pgdg/apt.postgresql.org.asc] \
https://apt.postgresql.org/pub/repos/apt ${VERSION_CODENAME}-pgdg main" \
        > /etc/apt/sources.list.d/pgdg.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends "postgresql-client-${POSTGRES_MAJOR}" \
    && apt-get purge -y curl && apt-get autoremove -y \
    && rm -rf /var/lib/apt/lists/*

# Install the dependencies first, so a code change does not reinstall them. The exact
# versions come from requirements.lock (scripts/lock_requirements.sh), so the image runs
# what the vulnerability check in Notities reads. The test tools are in requirements-dev.lock.
# Both hold the SHA-256 hash of every file; --require-hashes refuses any other file.
COPY pyproject.toml requirements.lock ./
RUN pip install --require-hashes -r requirements.lock

# Build Move itself with the locked setuptools instead of letting pip fetch the newest one
# unchecked (build isolation), and remove setuptools again in the same layer: it is only
# needed to build, and the running image holds just what requirements.lock lists.
COPY requirements-build.lock ./
COPY move ./move
RUN pip install --require-hashes -r requirements-build.lock \
    && pip install --no-deps --no-build-isolation . \
    && pip uninstall --yes setuptools

COPY alembic.ini ./
COPY migrations ./migrations
COPY scripts ./scripts

# Run as an ordinary user; the rawdata and back-up folders belong to that user.
RUN useradd --create-home --uid 1000 move \
    && mkdir -p /data/rawdata /data/backup \
    && chown -R move:move /data /app
USER move

EXPOSE 8000
CMD ["uvicorn", "move.web.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]


# The test image: the same application with pytest, respx and ruff, and the tests.
FROM base AS test
USER root
COPY requirements-dev.lock ./
RUN pip install --require-hashes -r requirements-dev.lock
# The Dockerfile too, for the test that checks how it installs packages.
COPY --chown=move:move Dockerfile ./
COPY --chown=move:move tests ./tests
USER move
CMD ["pytest"]


# The running image (the default target): the base without anything from the test stage.
FROM base AS app
