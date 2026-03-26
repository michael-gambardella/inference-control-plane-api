"""
app/schemas/auth.py

Pydantic schemas for authentication-related request/response bodies.
"""

from pydantic import BaseModel


class TokenPayload(BaseModel):
    """Claims extracted from a decoded JWT. Used internally as the CurrentUser type."""

    sub: str
    role: str = "viewer"


class TokenResponse(BaseModel):
    """Response body returned from the /auth/token endpoint."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int


class TokenRequest(BaseModel):
    """
    Request body for /auth/token.

    In a real platform this would validate against a user store or
    OAuth provider. Here we accept any non-empty credentials so the
    demo API is self-contained and explorable without a user database.
    """

    username: str
    password: str
    role: str = "viewer"  # "viewer" | "admin"