"""
app/core/security.py

JWT authentication and role-based access control (RBAC).

Design decisions:
  - Tokens carry a 'sub' (user identity) and a 'role' claim.
  - Dependencies are composable: require_role("admin") wraps
    get_current_user, so a single dependency enforces both checks.
  - No global state — settings are injected, making unit tests trivial.

Usage in routes:
    @router.post("/models")
    def create_model(
        payload: ModelCreate,
        user: CurrentUser = Depends(require_role("admin")),
    ): ...
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Annotated, Callable

from fastapi import Depends, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from app.core.config import Settings, get_settings
from app.core.exceptions import AuthenticationError, AuthorizationError
from app.schemas.auth import TokenPayload

_bearer = HTTPBearer(auto_error=False)


def create_access_token(subject: str, role: str, settings: Settings) -> str:
    """
    Encode a signed JWT access token.

    Args:
        subject:  Unique identifier for the token owner (e.g. user ID).
        role:     RBAC role string (e.g. "admin", "viewer").
        settings: Application settings (injected for testability).

    Returns:
        A compact, URL-safe signed JWT string.
    """
    expire = datetime.now(tz=timezone.utc) + timedelta(
        minutes=settings.access_token_expire_minutes
    )
    claims = {"sub": subject, "role": role, "exp": expire}
    return jwt.encode(claims, settings.secret_key, algorithm=settings.jwt_algorithm)


def _decode_token(token: str, settings: Settings) -> TokenPayload:
    """
    Decode and validate a JWT, raising AuthenticationError on any failure.

    Centralising decode logic here ensures route handlers never touch jose
    directly, and that error messages are consistent across the API.
    """
    try:
        raw = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[settings.jwt_algorithm],
        )
        return TokenPayload(sub=raw["sub"], role=raw.get("role", "viewer"))
    except (JWTError, KeyError) as exc:
        raise AuthenticationError("Invalid or expired token.") from exc


def get_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Security(_bearer)
    ] = None,
    settings: Annotated[Settings, Depends(get_settings)] = None,
) -> TokenPayload:
    """
    FastAPI dependency: validates the Bearer token and returns its payload.

    Raises AuthenticationError (→ HTTP 401) if the token is missing or invalid.
    """
    if credentials is None:
        raise AuthenticationError("Bearer token is required.")
    return _decode_token(credentials.credentials, settings)


def require_role(role: str) -> Callable[..., TokenPayload]:
    """
    Dependency factory: asserts that the authenticated user holds `role`.

    Composes on top of get_current_user so both auth and RBAC are enforced
    by a single dependency declaration in route handlers.

    Example:
        Depends(require_role("admin"))
    """

    def _check(user: Annotated[TokenPayload, Depends(get_current_user)]) -> TokenPayload:
        if user.role != role:
            raise AuthorizationError(
                f"This action requires the '{role}' role; "
                f"your token carries '{user.role}'."
            )
        return user

    _check.__name__ = f"require_{role}"
    return _check


# Convenience aliases used throughout the codebase.
CurrentUser = Annotated[TokenPayload, Depends(get_current_user)]
AdminUser = Annotated[TokenPayload, Depends(require_role("admin"))]