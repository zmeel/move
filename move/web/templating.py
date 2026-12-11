"""Shared Jinja2 template setup: helpers for CSRF, messages, local times and static files."""

from datetime import datetime
from functools import cache
from hashlib import sha256
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import Request
from fastapi.templating import Jinja2Templates
from jinja2 import pass_context
from jinja2.runtime import Context

from move import __version__
from move.config import get_settings
from move.web.auth import csrf_token, pop_flashes
from move.web.backup_view import size_text, state_label
from move.web.formatting import (
    distance_km_text,
    duration_text,
    pace_text,
    speed_kmh_text,
    whole_text,
)
from move.web.notes_markdown import render_notes
from move.web.viewer import viewer_of

WEB_DIR = Path(__file__).resolve().parent
STATIC_DIR = WEB_DIR / "static"
STATIC_FINGERPRINT_LENGTH = 12  # hexadecimal characters of the SHA-256 of a static file
DATE_TIME_FORMAT = "%d-%m-%Y %H:%M"
RUN_STATUS_LABELS = {
    "queued": "In wachtrij",
    "running": "Bezig",
    "succeeded": "Gelukt",
    "failed": "Mislukt",
}


def local_time(moment: datetime | None) -> str:
    """Show a UTC time in the display time zone (Europe/Amsterdam), e.g. '05-12-2026 14:30'."""
    if moment is None:
        return "–"
    return moment.astimezone(ZoneInfo(get_settings().display_timezone)).strftime(DATE_TIME_FORMAT)


def run_status_label(status: str) -> str:
    """Show the status of a synchronisation run in Dutch."""
    return RUN_STATUS_LABELS.get(status, status)


@cache
def static_fingerprint(path: str) -> str:
    """A short SHA-256 of a static file: it changes exactly when the file changes."""
    content = (STATIC_DIR / path).read_bytes()
    return sha256(content).hexdigest()[:STATIC_FINGERPRINT_LENGTH]


def fingerprinted_url(request: Request, path: str) -> str:
    """The URL of a static file with its fingerprint (?v=...), so a changed file has a new URL.

    Browsers then never use an old copy after an update, whatever they cached before. It is
    a path without scheme and host: behind an HTTPS reverse proxy the app sees plain HTTP, and
    browsers block "http://" scripts and stylesheets on an HTTPS page (mixed content).
    """
    url_path = request.app.url_path_for("static", path=path)
    return f"{url_path}?v={static_fingerprint(path)}"


@pass_context
def static_url(context: Context, path: str) -> str:
    """fingerprinted_url for templates: {{ static_url('style.css') }}."""
    return fingerprinted_url(context["request"], path)


templates = Jinja2Templates(directory=WEB_DIR / "templates")
templates.env.globals.update(csrf_token=csrf_token, pop_flashes=pop_flashes, version=__version__)
templates.env.globals["static_url"] = static_url
templates.env.globals["viewer_of"] = viewer_of
templates.env.filters["local_time"] = local_time
templates.env.filters["notes_html"] = render_notes
templates.env.filters["run_status"] = run_status_label
templates.env.filters["backup_size"] = size_text
templates.env.filters["restore_state"] = state_label
templates.env.filters.update(
    duration=duration_text,
    km=distance_km_text,
    kmh=speed_kmh_text,
    pace=pace_text,
    whole=whole_text,
)
