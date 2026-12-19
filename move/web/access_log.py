"""Keep the access log readable: Docker's health check, every 10 seconds, is left out.

Uvicorn logs each request as '%s - "%s %s HTTP/%s" %d' with the arguments client, method,
path with query string, HTTP version and status. Only successful health checks are dropped,
so a failing one still shows up.
"""

import logging

ACCESS_LOGGER = "uvicorn.access"
HEALTH_PATH = "/health"
HTTP_OK = 200
ACCESS_LOG_ARGUMENTS = 5  # client, method, path, HTTP version, status


class SuccessfulHealthCheckFilter(logging.Filter):
    """Drop successful requests for /health from the access log; anything else passes."""

    def filter(self, record: logging.LogRecord) -> bool:
        """False for a successful health check, True for every other record."""
        arguments = record.args
        if not isinstance(arguments, tuple) or len(arguments) != ACCESS_LOG_ARGUMENTS:
            return True
        _client, _method, path, _http_version, status = arguments
        return not (path == HEALTH_PATH and status == HTTP_OK)


def leave_out_health_checks() -> None:
    """Add the filter to the uvicorn access log, once."""
    access_logger = logging.getLogger(ACCESS_LOGGER)
    if not any(isinstance(item, SuccessfulHealthCheckFilter) for item in access_logger.filters):
        access_logger.addFilter(SuccessfulHealthCheckFilter())
