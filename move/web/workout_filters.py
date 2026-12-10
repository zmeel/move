"""Read the filters of the workouts list from the URL. Pure: query parameters in, filter out.

Dates in the URL are local dates (Europe/Amsterdam); the filter holds UTC times. Invalid
values are ignored, so a hand-edited URL never gives an error page.
"""

from collections.abc import Mapping
from datetime import date, datetime, time, timedelta
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from move.db.queries.workout_list import DEFAULT_SORT, SORT_COLUMNS, WorkoutFilter

FILTER_PARAMETERS = ("account", "sport", "from", "to", "sort", "order", "page")


def positive_int_or_none(text: str | None) -> int | None:
    """Return a positive whole number from text, or None."""
    return int(text) if text and text.isdecimal() and int(text) > 0 else None


def date_or_none(text: str | None) -> date | None:
    """Return a date from 'yyyy-mm-dd', or None."""
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        return None


def local_midnight_utc(day: date | None, zone: ZoneInfo) -> datetime | None:
    """Return the start of a local day as a UTC-aware time."""
    return None if day is None else datetime.combine(day, time.min, tzinfo=zone)


def day_after(day: date | None) -> date | None:
    """Return the next day, so a period 'to' a date includes that whole date."""
    return None if day is None else day + timedelta(days=1)


def parse_workout_filter(
    parameters: Mapping[str, str], zone: ZoneInfo, visible_account_ids: frozenset[int] | None
) -> WorkoutFilter:
    """Build the list filter within the viewer's accounts; 'to' includes the whole local day."""
    sort = parameters.get("sort", DEFAULT_SORT)
    return WorkoutFilter(
        visible_account_ids=visible_account_ids,
        account_id=positive_int_or_none(parameters.get("account")),
        sport_code=parameters.get("sport") or None,
        start_from=local_midnight_utc(date_or_none(parameters.get("from")), zone),
        start_before=local_midnight_utc(day_after(date_or_none(parameters.get("to"))), zone),
        sort=sort if sort in SORT_COLUMNS else DEFAULT_SORT,
        descending=parameters.get("order") != "asc",
        page=positive_int_or_none(parameters.get("page")) or 1,
    )


def list_url(parameters: Mapping[str, str], **changes: str | int) -> str:
    """Return the list URL with the current filters and some changed, e.g. page=2."""
    merged = {name: parameters.get(name, "") for name in FILTER_PARAMETERS}
    merged.update({name: str(value) for name, value in changes.items()})
    query = urlencode({name: value for name, value in merged.items() if value})
    return f"/workouts?{query}" if query else "/workouts"


def sort_url(parameters: Mapping[str, str], column: str) -> str:
    """Link for a column header: sort on it, or flip the order when it is already sorted."""
    is_current = parameters.get("sort", DEFAULT_SORT) == column
    flipped = "asc" if parameters.get("order") != "asc" else "desc"
    return list_url(parameters, sort=column, order=flipped if is_current else "desc", page=1)
