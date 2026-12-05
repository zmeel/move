"""Errors of the Sports Tracker client. Messages never contain the session key."""


class SportsTrackerError(Exception):
    """Something went wrong while talking to Sports Tracker."""


class AuthenticationError(SportsTrackerError):
    """Sports Tracker rejected the session key (HTTP 401 or 403): a new key is needed."""


class NotFoundError(SportsTrackerError):
    """Sports Tracker does not have what was asked for (HTTP 404)."""


class ApiError(SportsTrackerError):
    """Any other failure: an error status, an error in the answer, or no answer at all."""
