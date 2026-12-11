"""Checking the forms of the planning page: names, waypoints, sharing and notes."""

from collections.abc import Mapping
from dataclasses import dataclass

from move.db.models.plans import WAYPOINT_CATEGORIES
from move.web.forms import FormResult

MAX_PLAN_NAME_LENGTH = 100
MAX_DAY_NAME_LENGTH = 200
MAX_WAYPOINT_NAME_LENGTH = 100
MAX_WAYPOINT_NOTE_LENGTH = 2000
MAX_NOTES_LENGTH = 50_000
MAX_LATITUDE = 90.0
MAX_LONGITUDE = 180.0
MEMBER_PREFIX = "member_"
WAYPOINT_PREFIX = "waypoint_"


def parse_name(form: Mapping[str, str], max_length: int, label: str = "Naam") -> FormResult:
    """A required name of at most max_length characters, in values['name']."""
    name = " ".join(form.get("name", "").split())
    result = FormResult(values={"name": name})
    if not name:
        result.errors["name"] = f"{label} is verplicht."
    elif len(name) > max_length:
        result.errors["name"] = f"{label} mag hoogstens {max_length} tekens zijn."
    return result


def parse_coordinate(raw: str, limit: float) -> float | None:
    """A latitude or longitude within ±limit, or None."""
    try:
        value = float(raw)
    except ValueError:
        return None
    return value if -limit <= value <= limit else None


def add_position(result: FormResult, form: Mapping[str, str]) -> None:
    """lat and lon of a new waypoint, chosen by clicking the map."""
    lat = parse_coordinate(form.get("lat", ""), MAX_LATITUDE)
    lon = parse_coordinate(form.get("lon", ""), MAX_LONGITUDE)
    if lat is None or lon is None:
        result.errors["position"] = (
            "Kies eerst een plek: zet op de kaart ➕ Waypoint toevoegen aan en tik op een plek."
        )
    result.values |= {"lat": lat, "lon": lon}


def parse_waypoint_form(form: Mapping[str, str], is_new: bool) -> FormResult:
    """Category, name and note of a waypoint; a new one also needs its place."""
    result = parse_name(form, MAX_WAYPOINT_NAME_LENGTH)
    category = form.get("category", "")
    if category not in WAYPOINT_CATEGORIES:
        result.errors["category"] = "Kies een soort."
    note = form.get("note", "").strip()
    if len(note) > MAX_WAYPOINT_NOTE_LENGTH:
        result.errors["note"] = f"De notitie mag hoogstens {MAX_WAYPOINT_NOTE_LENGTH} tekens zijn."
    result.values |= {"category": category, "note": note}
    if is_new:
        add_position(result, form)
    return result


def ticked_ids(form: Mapping[str, str], prefix: str) -> set[int]:
    """The ids of the ticked boxes named '<prefix><id>'."""
    ids = set()
    for name in form:
        suffix = name.removeprefix(prefix)
        if name.startswith(prefix) and suffix.isdecimal():
            ids.add(int(suffix))
    return ids


def parse_sharing(form: Mapping[str, str], user_ids: set[int]) -> tuple[set[int], bool]:
    """The ticked users (only existing ones) and whether the admin was ticked."""
    return ticked_ids(form, MEMBER_PREFIX) & user_ids, "admin" in form


def parse_point(form: Mapping[str, str]) -> tuple[float, float] | None:
    """(lat, lon) of a place clicked on the map, or None if either is missing or invalid."""
    lat = parse_coordinate(form.get("lat", ""), MAX_LATITUDE)
    lon = parse_coordinate(form.get("lon", ""), MAX_LONGITUDE)
    return None if lat is None or lon is None else (lat, lon)


def parse_notes_form(form: Mapping[str, str]) -> FormResult:
    """The notes text and the version the page showed."""
    text = form.get("notes", "").replace("\r\n", "\n")
    version = form.get("notes_version", "")
    result = FormResult(
        values={"text": text, "read_version": int(version) if version.isdecimal() else -1}
    )
    if len(text) > MAX_NOTES_LENGTH:
        result.errors["notes"] = f"De notities mogen hoogstens {MAX_NOTES_LENGTH} tekens zijn."
    return result


@dataclass(frozen=True)
class TaskTick:
    """A task ticked or unticked on the page: its line in the notes and the version shown."""

    line_index: int
    done: bool
    read_version: int


def parse_task_form(form: Mapping[str, str]) -> TaskTick | None:
    """The tick from the page, or None when a number is missing."""
    line, version = form.get("line", ""), form.get("notes_version", "")
    if not (line.isdecimal() and version.isdecimal()):
        return None
    return TaskTick(int(line), form.get("done") == "1", int(version))
