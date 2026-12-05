# Move: one image for both the web app and the background worker.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Install the dependencies first, so a code change does not reinstall them.
COPY pyproject.toml ./
RUN python -c "import tomllib; p = tomllib.load(open('pyproject.toml', 'rb'))['project']; \
print('\n'.join(p['dependencies'] + p['optional-dependencies']['dev']))" > /tmp/requirements.txt \
    && pip install -r /tmp/requirements.txt

COPY move ./move
RUN pip install --no-deps .

COPY alembic.ini ./
COPY migrations ./migrations
COPY tests ./tests
COPY scripts ./scripts

# Run as an ordinary user; the rawdata folder belongs to that user.
RUN useradd --create-home --uid 1000 move \
    && mkdir -p /data/rawdata \
    && chown -R move:move /data /app
USER move

EXPOSE 8000
CMD ["uvicorn", "move.web.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
