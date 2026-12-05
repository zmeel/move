"""Helpers to read the synthetic FIT fixtures (made by scripts/make_fit_fixtures.py)."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

from move.importer.fit_parser import parse_fit
from move.importer.fit_types import ParsedFit

FIT_DIR = Path(__file__).resolve().parent / "fixtures" / "fit"
FIXTURE_START = datetime(2024, 5, 1, 8, 0, 0, tzinfo=UTC)


def fit_bytes(name: str) -> bytes:
    """Return the bytes of a FIT fixture, e.g. 'walking'."""
    return (FIT_DIR / f"{name}.fit").read_bytes()


def parsed_fixture(name: str) -> ParsedFit:
    """Return a parsed FIT fixture."""
    return parse_fit(fit_bytes(name))


def at_second(second: int) -> datetime:
    """Return the fixture time `second` seconds after the start."""
    return FIXTURE_START + timedelta(seconds=second)
