"""Refuse request bodies above a limit, before anything parses them.

Starlette writes uploaded files to temporary files as they arrive, so without a limit one
request could fill the disk. The limit is checked on the Content-Length header and again on
the bytes that actually arrive (a client can leave the header out or lie).
"""

from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

MAX_REQUEST_BYTES = 120 * 1024 * 1024  # a few large GPX files with room for the form fields
HTTP_CONTENT_TOO_LARGE = 413
TOO_LARGE_TEXT = "Het verzoek is te groot (hoogstens 120 MB tegelijk)."


class BodyTooLargeError(Exception):
    """More bytes arrived than the limit allows."""


def declared_length(scope: Scope) -> int | None:
    """The Content-Length header as a number, or None when it is missing or invalid."""
    for name, value in scope.get("headers", []):
        if name == b"content-length":
            return int(value) if value.isdigit() else None
    return None


class BodySizeLimitMiddleware:
    """ASGI middleware: answer 413 to a body larger than max_bytes."""

    def __init__(self, app: ASGIApp, max_bytes: int = MAX_REQUEST_BYTES) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Pass the request on, counting the bytes of its body."""
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        if (declared_length(scope) or 0) > self.max_bytes:
            return await too_large(scope, receive, send)
        try:
            await self.app(scope, self.counting(receive), send)
        except BodyTooLargeError:
            await too_large(scope, receive, send)

    def counting(self, receive: Receive) -> Receive:
        """A receive that raises BodyTooLargeError once the body passes the limit."""
        received = 0

        async def receive_counted() -> Message:
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > self.max_bytes:
                raise BodyTooLargeError
            return message

        return receive_counted


async def too_large(scope: Scope, receive: Receive, send: Send) -> None:
    """Answer 413 Content Too Large."""
    response = PlainTextResponse(TOO_LARGE_TEXT, status_code=HTTP_CONTENT_TOO_LARGE)
    await response(scope, receive, send)
