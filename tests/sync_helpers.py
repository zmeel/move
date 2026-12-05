"""Shared set-up for the synchronisation tests: a mocked Sports Tracker with fixtures."""

import copy
import json
from pathlib import Path

import respx
from cryptography.fernet import Fernet
from sqlalchemy.orm import Session

from move.importer.sync import sync_account
from move.sportstracker.client import BASE_URL, SportsTrackerClient
from tests.fit_fixtures import fit_bytes

LIST_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "api" / "workout_list.json"
WORKOUTS_URL = f"{BASE_URL}/workouts"
FIT_BY_WORKOUT_KEY = {
    "synthetic0000000000walk1": "walking",
    "synthetic000000000indoor1": "indoor_cycling",
    "synthetic00000000000swim1": "swim_without_records",
}
TEST_ENCRYPTION_KEY = Fernet.generate_key().decode()


def workout_list() -> dict:
    """A fresh copy of the synthetic workout list envelope."""
    return copy.deepcopy(json.loads(LIST_FIXTURE.read_text()))


def mock_fit_downloads(router: respx.Router) -> dict[str, respx.Route]:
    """Serve the FIT fixtures for the three synthetic workouts; return the routes."""
    return {
        key: router.get(f"{BASE_URL}/workout/exportFit/{key}").respond(content=fit_bytes(name))
        for key, name in FIT_BY_WORKOUT_KEY.items()
    }


def client_without_waiting(session_key: str) -> SportsTrackerClient:
    """A real client that does not sleep between requests (the HTTP is mocked)."""
    return SportsTrackerClient(session_key, sleep=lambda _seconds: None)


def import_fixture_workouts(session: Session, account_id: int, rawdata_dir: Path) -> None:
    """Import the three synthetic workouts for an account through the real sync code."""
    with respx.mock:
        respx.get(WORKOUTS_URL).respond(json=workout_list())
        mock_fit_downloads(respx.mock)
        sync_account(session, account_id, client_without_waiting, rawdata_dir)
