"""Checking the forms of the page Inspiratie: what to join in an upload, and the name, the note
and the link of a route.
"""

from collections.abc import Mapping
from urllib.parse import urlsplit

from move.db.models.inspiration import MAX_INSPIRATION_NAME_LENGTH, MAX_SOURCE_URL_LENGTH
from move.planning.import_inspiration import Joining, JoinMode
from move.web.forms import FormResult
from move.web.plan_forms import parse_name

MAX_INSPIRATION_NOTE_LENGTH = 2000
LINK_SCHEMES = ("http", "https")  # never javascript: or data:, the page makes it a link


def is_web_link(url: str) -> bool:
    """An http(s) address with a host, without spaces or control characters."""
    if not url.isprintable() or " " in url:
        return False
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return parts.scheme in LINK_SCHEMES and bool(parts.hostname)


def parse_joining(form: Mapping[str, object]) -> Joining:
    """The choice of the upload form; an unknown one is a route per file, as the form starts."""
    chosen = str(form.get("joining", ""))
    mode = JoinMode(chosen) if chosen in set(JoinMode) else JoinMode.PER_FILE
    return Joining(mode, str(form.get("joined_name", "")).strip())


def parse_inspiration_form(form: Mapping[str, str]) -> FormResult:
    """Name (required), note and source_url (may both be empty)."""
    result = parse_name(form, MAX_INSPIRATION_NAME_LENGTH)
    note, source_url = form.get("note", "").strip(), form.get("source_url", "").strip()
    if len(note) > MAX_INSPIRATION_NOTE_LENGTH:
        longest = MAX_INSPIRATION_NOTE_LENGTH
        result.errors["note"] = f"De notitie mag hoogstens {longest} tekens zijn."
    if source_url and not is_web_link(source_url):
        result.errors["source_url"] = "De link moet beginnen met http:// of https://."
    elif len(source_url) > MAX_SOURCE_URL_LENGTH:
        result.errors["source_url"] = f"De link mag hoogstens {MAX_SOURCE_URL_LENGTH} tekens zijn."
    result.values |= {"note": note, "source_url": source_url}
    return result
