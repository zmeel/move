"""Access to the web app: one admin account from .env, a signed session cookie and CSRF tokens.

The cookie is signed with a key derived from MOVE_ENCRYPTION_KEY, so no extra setting is
needed. It holds only the user name, the CSRF token and pending messages.
"""

import hashlib
import hmac
import secrets
from typing import Annotated

from fastapi import Form, HTTPException, Request

from move.config import get_settings
from move.security.encryption import EncryptionKeyError, build_fernet, configured_key
from move.security.passwords import verify_password

SESSION_COOKIE = "move_session"
SESSION_MAX_AGE_S = 14 * 24 * 3600
SESSION_SECRET_LABEL = b"move-session-cookie"
HTTP_FORBIDDEN = 403


class LoginRequiredError(Exception):
    """The page needs a logged-in admin; the app redirects to the login page."""


def session_secret() -> str:
    """Key that signs the session cookie: derived from MOVE_ENCRYPTION_KEY, else random.

    A random key works until the app restarts; the login page then asks for the setting.
    """
    encryption_key = configured_key()
    if not encryption_key:
        return secrets.token_hex(32)
    return hmac.new(encryption_key.encode(), SESSION_SECRET_LABEL, hashlib.sha256).hexdigest()


def missing_settings() -> list[str]:
    """Return the .env settings that must be filled in before anyone can log in."""
    missing = []
    try:
        build_fernet()
    except EncryptionKeyError:
        missing.append("MOVE_ENCRYPTION_KEY")
    if get_settings().admin_password_hash is None:
        missing.append("MOVE_ADMIN_PASSWORD_HASH")
    return missing


def credentials_valid(username: str, password: str) -> bool:
    """Check a login against MOVE_ADMIN_USERNAME and MOVE_ADMIN_PASSWORD_HASH."""
    settings = get_settings()
    if settings.admin_password_hash is None:
        return False
    name_matches = hmac.compare_digest(username.encode(), settings.admin_username.encode())
    password_matches = verify_password(password, settings.admin_password_hash.get_secret_value())
    return name_matches and password_matches


def require_admin(request: Request) -> str:
    """Dependency for protected pages: return the admin name or redirect to the login page."""
    username = request.session.get("user")
    if not username:
        raise LoginRequiredError
    return username


def csrf_token(request: Request) -> str:
    """Return the CSRF token of this session, creating it on first use."""
    if "csrf_token" not in request.session:
        request.session["csrf_token"] = secrets.token_urlsafe(32)
    return request.session["csrf_token"]


def verify_csrf(request: Request, csrf_token: Annotated[str, Form()] = "") -> None:
    """Dependency for forms: refuse a POST whose CSRF token does not match the session."""
    expected = request.session.get("csrf_token", "")
    if not expected or not hmac.compare_digest(csrf_token.encode(), expected.encode()):
        raise HTTPException(HTTP_FORBIDDEN, "Ongeldig formulier. Laad de pagina opnieuw.")


def safe_next_path(next_path: str | None) -> str:
    """Return where to go after login: only paths on this site, never another domain."""
    if next_path and next_path.startswith("/") and not next_path.startswith("//"):
        return next_path
    return "/"


def flash(request: Request, message: str, kind: str = "info") -> None:
    """Remember a message for the next page (kind: info, success or error)."""
    request.session.setdefault("flashes", []).append({"message": message, "kind": kind})


def pop_flashes(request: Request) -> list[dict[str, str]]:
    """Return and forget the pending messages."""
    return request.session.pop("flashes", [])
