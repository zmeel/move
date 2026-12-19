"""Docker's health check every 10 seconds stays out of the access log; the rest stays in."""

import logging

from move.web.access_log import (
    ACCESS_LOGGER,
    SuccessfulHealthCheckFilter,
    leave_out_health_checks,
)

ACCESS_FORMAT = '%s - "%s %s HTTP/%s" %d'


def access_record(path: str, status: int) -> logging.LogRecord:
    """A record as uvicorn writes it for one request."""
    arguments = ("127.0.0.1:57384", "GET", path, "1.1", status)
    return logging.LogRecord(ACCESS_LOGGER, logging.INFO, "", 0, ACCESS_FORMAT, arguments, None)


def test_only_successful_health_checks_are_left_out() -> None:
    health_filter = SuccessfulHealthCheckFilter()
    assert not health_filter.filter(access_record("/health", 200))
    assert health_filter.filter(access_record("/health", 503))
    assert health_filter.filter(access_record("/", 200))
    assert health_filter.filter(access_record("/health?details", 200))


def test_other_records_pass() -> None:
    record = logging.LogRecord(ACCESS_LOGGER, logging.INFO, "", 0, "started", None, None)
    assert SuccessfulHealthCheckFilter().filter(record)


def test_the_filter_is_added_once() -> None:
    leave_out_health_checks()
    leave_out_health_checks()
    filters = logging.getLogger(ACCESS_LOGGER).filters
    assert sum(isinstance(item, SuccessfulHealthCheckFilter) for item in filters) == 1
