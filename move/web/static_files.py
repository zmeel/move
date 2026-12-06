"""Static files (CSS, JavaScript) that the browser checks again before every use.

Templates link them with a fingerprint (static_url in templating.py), so a changed file also
gets a new URL; the header covers files that are opened without one."""

from os import PathLike, stat_result

from fastapi.staticfiles import StaticFiles
from starlette.responses import Response
from starlette.types import Scope

REVALIDATE = "no-cache"  # keep a copy, but ask the server first; unchanged files cost a 304


class RevalidatedStaticFiles(StaticFiles):
    """StaticFiles with Cache-Control: no-cache, so a new version of Move shows at once."""

    def file_response(
        self,
        full_path: PathLike[str],
        stat_result: stat_result,
        scope: Scope,
        status_code: int = 200,
    ) -> Response:
        """The file (or 304 Not Modified) with a header that makes the browser revalidate."""
        response = super().file_response(full_path, stat_result, scope, status_code)
        response.headers["Cache-Control"] = REVALIDATE
        return response
