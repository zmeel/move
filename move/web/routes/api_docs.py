"""The OpenAPI description and its documentation page, only for logged-in users.

FastAPI serves /docs and /openapi.json to anyone by default; they list every endpoint.
"""

from fastapi import APIRouter, Depends, Request
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse, JSONResponse

from move.web.viewer import current_viewer

OPENAPI_URL = "/openapi.json"
router = APIRouter(include_in_schema=False, dependencies=[Depends(current_viewer)])


@router.get(OPENAPI_URL)
def openapi_description(request: Request) -> JSONResponse:
    """The OpenAPI description of the Move API."""
    return JSONResponse(request.app.openapi())


@router.get("/docs")
def api_documentation() -> HTMLResponse:
    """The Swagger page that shows the OpenAPI description."""
    return get_swagger_ui_html(openapi_url=OPENAPI_URL, title="Move API")
