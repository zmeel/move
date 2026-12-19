"""What makes Move a web app on the home screen of a phone: the manifest, the service worker,
the icons and the page shown when there is no connection. None of it holds personal data, so it is
served without logging in (a phone fetches the manifest without the session cookie).

The service worker is served at /sw.js and not under /static, because a service worker only
controls the pages below its own path.
"""

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from move.web.templating import STATIC_DIR, fingerprinted_url, templates

SERVICE_WORKER = STATIC_DIR / "js" / "service_worker.js"
FAVICON = STATIC_DIR / "icons" / "favicon-32.png"
NO_CACHE = {"Cache-Control": "no-cache"}  # a new version of the service worker counts at once
THEME_COLOR = "#0b6e4f"  # --accent in style.css
BACKGROUND_COLOR = "#f8f9fa"  # --background in style.css
ICON_SIZES_PX = (192, 512)

router = APIRouter()


@router.get("/sw.js")
def service_worker() -> FileResponse:
    """The service worker, for every page of Move (its scope is /)."""
    return FileResponse(SERVICE_WORKER, media_type="text/javascript", headers=NO_CACHE)


@router.get("/favicon.ico", include_in_schema=False)
def favicon() -> FileResponse:
    """The icon browsers ask for on their own, whatever the page links to (a PNG will do)."""
    return FileResponse(FAVICON, media_type="image/png", headers=NO_CACHE)


def manifest_icons(request: Request) -> list[dict]:
    """The home screen icons, rendered from logo.svg by scripts/render_icons.js."""
    return [
        {
            "src": fingerprinted_url(request, f"icons/icon-{size}.png"),
            "sizes": f"{size}x{size}",
            "type": "image/png",
        }
        for size in ICON_SIZES_PX
    ]


@router.get("/manifest.webmanifest")
def manifest(request: Request) -> JSONResponse:
    """The web app manifest: Move opens full screen from the home screen, with its own icon."""
    content = {
        "name": "Move",
        "short_name": "Move",
        "lang": "nl",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "theme_color": THEME_COLOR,
        "background_color": BACKGROUND_COLOR,
        "icons": manifest_icons(request),
    }
    return JSONResponse(content, media_type="application/manifest+json", headers=NO_CACHE)


@router.get("/offline")
def offline_page(request: Request) -> HTMLResponse:
    """Shown by the service worker for a page it has not kept; lists the plans kept offline."""
    return templates.TemplateResponse(request, "offline.html", {})
