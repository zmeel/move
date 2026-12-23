"""Reading the GPX files of an upload form and reporting what the import did."""

from fastapi import HTTPException, Request
from starlette.datastructures import FormData, UploadFile  # what request.form() returns

from move.planning.import_gpx import MAX_GPX_BYTES, ImportResult
from move.web.auth import flash

FILE_FIELD = "gpx"
MAX_GPX_FILES = 50
HTTP_BAD_REQUEST = 400


async def uploaded_files(form: FormData, max_files: int = MAX_GPX_FILES) -> list[tuple[str, bytes]]:
    """(file name, content) of every chosen file; one byte over the limit is enough to refuse."""
    chosen = form.getlist(FILE_FIELD)
    if len(chosen) > max_files:
        raise HTTPException(HTTP_BAD_REQUEST, f"Hoogstens {max_files} GPX-bestanden tegelijk.")
    uploads = []
    for upload in chosen:
        if isinstance(upload, UploadFile) and upload.filename:
            uploads.append((upload.filename, await upload.read(MAX_GPX_BYTES + 1)))
    return uploads


def day_count_text(count: int) -> str:
    """'1 dag' or 'n dagen'."""
    return f"{count} dag" if count == 1 else f"{count} dagen"


def waypoint_count_text(count: int) -> str:
    """'1 waypoint' or 'n waypoints'."""
    return f"{count} waypoint" if count == 1 else f"{count} waypoints"


def flash_import_result(request: Request, result: ImportResult, prefix: str = "") -> None:
    """Report the added days and waypoints, and every refused file as an error."""
    if result.days or result.waypoints or prefix:
        counts = f"{day_count_text(result.days)} en {waypoint_count_text(result.waypoints)}"
        added = f"{counts} toegevoegd."
        flash(request, f"{prefix} {added}".strip(), "success")
    for error in result.errors:
        flash(request, f"Niet ingelezen: {error}", "error")
