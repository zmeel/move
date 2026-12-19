"""The OpenAPI description and its documentation page, only for logged-in users.

FastAPI serves /docs and /openapi.json to anyone by default; they list every endpoint.
The Swagger page loads its script and style from a CDN and starts with an inline script, so it
gets a wider content security policy than the rest of Move.
"""

from fastapi import APIRouter, Depends, Request
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse, JSONResponse

from move.web.viewer import current_viewer

OPENAPI_URL = "/openapi.json"
SWAGGER_CDN = "https://cdn.jsdelivr.net"
SWAGGER_FAVICON_HOST = "https://fastapi.tiangolo.com"
SWAGGER_CONTENT_SECURITY_POLICY = "; ".join(
    [
        "default-src 'self'",
        f"script-src 'self' 'unsafe-inline' {SWAGGER_CDN}",
        f"style-src 'self' 'unsafe-inline' {SWAGGER_CDN}",
        f"img-src 'self' data: {SWAGGER_FAVICON_HOST}",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)
router = APIRouter(include_in_schema=False, dependencies=[Depends(current_viewer)])


@router.get(OPENAPI_URL)
def openapi_description(request: Request) -> JSONResponse:
    """The OpenAPI description of the Move API."""
    return JSONResponse(request.app.openapi())


@router.get("/docs")
def api_documentation() -> HTMLResponse:
    """The Swagger page that shows the OpenAPI description."""
    page = get_swagger_ui_html(openapi_url=OPENAPI_URL, title="Move API")
    page.headers["Content-Security-Policy"] = SWAGGER_CONTENT_SECURITY_POLICY
    return page
