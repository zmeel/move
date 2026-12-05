"""Settings come from the environment; the worker schedules the synchronisation."""

import logging

import pytest

from move.config import Settings
from move.worker import SYNC_JOB_ID, build_scheduler, main, parse_arguments


def test_settings_are_read_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MOVE_SYNC_INTERVAL_MINUTES", "30")
    monkeypatch.setenv("MOVE_ENCRYPTION_KEY", "not-a-real-key")
    settings = Settings(_env_file=None)
    assert settings.sync_interval_minutes == 30
    assert "not-a-real-key" not in repr(settings)


def test_settings_have_safe_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MOVE_API_REQUESTS_PER_SECOND", raising=False)
    monkeypatch.setenv("MOVE_ENCRYPTION_KEY", "")  # an empty line in .env means "not set"
    settings = Settings(_env_file=None)
    assert settings.api_requests_per_second == 1.0
    assert settings.encryption_key is None


def test_scheduler_runs_sync_at_the_configured_interval() -> None:
    job = build_scheduler(interval_minutes=45).get_job(SYNC_JOB_ID)
    assert job.trigger.interval.total_seconds() == 45 * 60
    assert job.max_instances == 1


def test_sync_now_runs_once_and_stops(caplog: pytest.LogCaptureFixture) -> None:
    assert parse_arguments(["--sync-now"]).sync_now is True
    with caplog.at_level(logging.INFO, logger="move.worker"):
        main(["--sync-now"])
    assert "phase 2" in caplog.text
