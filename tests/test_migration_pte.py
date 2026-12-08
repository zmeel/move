"""Migration 0008 fills workouts.suunto_pte from raw_summary the same way the importer does."""

import importlib.util
import json

import pytest
from sqlalchemy import Engine, text

from move.importer.summary import pte_of
from tests.conftest import PROJECT_ROOT

pytestmark = pytest.mark.integration

MIGRATION_FILE = PROJECT_ROOT / "migrations" / "versions" / "0008_workout_suunto_pte.py"
SUMMARIES = [
    {"extensions": [{"type": "FitnessExtension"}, {"type": "SummaryExtension", "pte": 2.7}]},
    {"pte": 7.0, "extensions": [{"pte": 0}, {"pte": "2"}, {"pte": 4.2}]},
    {"a": [{"b": {"pte": 3.1}}]},
    {"extensions": [{"pte": None}]},
    {"hrdata": {"avg": 120}},
]


def pte_path() -> str:
    """The JSON path the migration uses."""
    spec = importlib.util.spec_from_file_location("migration_0008", MIGRATION_FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.PTE_PATH


def test_migration_path_finds_the_same_pte_as_the_importer(engine: Engine) -> None:
    query = text(
        "SELECT (jsonb_path_query_first(CAST(:doc AS jsonb), CAST(:path AS jsonpath)))::float"
    )
    with engine.connect() as connection:
        found = [
            connection.execute(query, {"doc": json.dumps(doc), "path": pte_path()}).scalar_one()
            for doc in SUMMARIES
        ]
    assert found == [pte_of(doc) for doc in SUMMARIES]
    assert found == [2.7, 4.2, 3.1, None, None]
