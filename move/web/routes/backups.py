"""Restoring a database back-up from the settings page (admin only).

The web app only records the request; the worker makes a safety back-up first, pauses
synchronisation and restores the back-up (see move.backup.jobs).
"""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse

from move.backup.files import find_backup
from move.backup.status import REQUESTED, RestoreStatus, read_status, write_status
from move.config import get_settings
from move.web.auth import flash, verify_csrf
from move.web.dependencies import FormFields
from move.web.viewer import require_admin

HTTP_SEE_OTHER = 303
BACKUP_ANCHOR = "/settings#backups"
router = APIRouter(dependencies=[Depends(require_admin), Depends(verify_csrf)])


def back_to_backups(request: Request, message: str, kind: str) -> RedirectResponse:
    """Show a message and return to the back-up section of the settings page."""
    flash(request, message, kind)
    return RedirectResponse(BACKUP_ANCHOR, status_code=HTTP_SEE_OTHER)


@router.post("/settings/backups/restore")
def request_restore(request: Request, form: FormFields) -> RedirectResponse:
    """Ask the worker to restore the chosen back-up, unless a restore is already under way."""
    directory = get_settings().backup_dir
    backup = find_backup(directory, str(form.get("backup", "")))
    if backup is None:
        return back_to_backups(request, "Deze back-up bestaat niet (meer).", "error")
    current = read_status(directory)
    if current is not None and current.active:
        return back_to_backups(request, "Er wordt al een back-up teruggezet.", "error")
    write_status(directory, RestoreStatus(REQUESTED, backup.name, datetime.now(UTC)))
    message = f"Terugzetten van {backup.name} aangevraagd. De worker begint binnen een minuut."
    return back_to_backups(request, message, "success")
