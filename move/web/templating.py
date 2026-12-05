"""Shared Jinja2 template setup: helpers for CSRF, messages and local times."""

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi.templating import Jinja2Templates

from move import __version__
from move.config import get_settings
from move.web.auth import csrf_token, pop_flashes
from move.web.formatting import (
    distance_km_text,
    duration_text,
    pace_text,
    speed_kmh_text,
    whole_text,
)

WEB_DIR = Path(__file__).resolve().parent
STATIC_DIR = WEB_DIR / "static"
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


templates = Jinja2Templates(directory=WEB_DIR / "templates")
templates.env.globals.update(csrf_token=csrf_token, pop_flashes=pop_flashes, version=__version__)
templates.env.filters["local_time"] = local_time
templates.env.filters["run_status"] = run_status_label
templates.env.filters.update(
    duration=duration_text,
    km=distance_km_text,
    kmh=speed_kmh_text,
    pace=pace_text,
    whole=whole_text,
)
