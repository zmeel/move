"""Headers that limit what a browser does with Move pages.

X-Frame-Options and frame-ancestors stop another site from showing Move in a frame and tricking
a logged-in user into clicking (clickjacking); nosniff stops a browser from running a file as a
script. The referrer policy keeps paths (with workout and plan ids) within Move, but still sends
the origin to other sites: the OpenStreetMap tile servers refuse requests without a Referer.
The content security policy only runs scripts from Move itself, never inline ones, so injected
HTML cannot run script. Styles may be inline (style attributes, and htmx adds a style element).
HSTS, only when Move is reached over https only (secure cookies), keeps the browser on https.
"""

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

TILE_SERVER = "https://tile.openstreetmap.org"
CONTENT_SECURITY_POLICY = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self' 'unsafe-inline'",
        f"img-src 'self' data: {TILE_SERVER}",
        f"connect-src 'self' {TILE_SERVER}",  # the service worker fetches the tiles
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)
HSTS_MAX_AGE_S = 365 * 24 * 3600
SECURITY_HEADERS = {
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Content-Security-Policy": CONTENT_SECURITY_POLICY,
}
HSTS_HEADERS = {"Strict-Transport-Security": f"max-age={HSTS_MAX_AGE_S}"}


class SecurityHeadersMiddleware:
    """ASGI middleware: add the security headers to every HTTP response that lacks them."""

    def __init__(self, app: ASGIApp, hsts: bool = False) -> None:
        self.app = app
        self.headers = SECURITY_HEADERS | (HSTS_HEADERS if hsts else {})

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Pass the request on and add the headers when the response starts."""
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in self.headers.items():
                    headers.setdefault(name, value)
            await send(message)

        await self.app(scope, receive, send_with_headers)
