"""
app/core/exceptions.py

Typed exception hierarchy for the control plane.

Every exception maps to a specific HTTP status and a machine-readable
error code. Callers can catch specific types without parsing messages,
and the global handler in main.py converts them to consistent JSON responses.

Usage:
    raise ModelNotFoundError(model_id="llama-3-8b-v1")
    # → HTTP 404 {"error": "MODEL_NOT_FOUND", "detail": "..."}
"""

from __future__ import annotations


class ControlPlaneError(Exception):
    """Base for all domain errors. Never raise this directly."""

    http_status: int = 500
    error_code: str = "INTERNAL_ERROR"

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class NotFoundError(ControlPlaneError):
    http_status = 404
    error_code = "NOT_FOUND"


class ModelNotFoundError(NotFoundError):
    error_code = "MODEL_NOT_FOUND"

    def __init__(self, model_id: str) -> None:
        super().__init__(f"Model '{model_id}' does not exist.")
        self.model_id = model_id


class DeploymentNotFoundError(NotFoundError):
    error_code = "DEPLOYMENT_NOT_FOUND"

    def __init__(self, deployment_id: str) -> None:
        super().__init__(f"Deployment '{deployment_id}' does not exist.")
        self.deployment_id = deployment_id


class ApiKeyNotFoundError(NotFoundError):
    error_code = "API_KEY_NOT_FOUND"

    def __init__(self, key_id: str) -> None:
        super().__init__(f"API key '{key_id}' does not exist.")


class ConflictError(ControlPlaneError):
    http_status = 409
    error_code = "CONFLICT"


class ModelAlreadyExistsError(ConflictError):
    error_code = "MODEL_ALREADY_EXISTS"

    def __init__(self, name: str, version: str) -> None:
        super().__init__(f"Model '{name}:{version}' already exists.")


class ValidationError(ControlPlaneError):
    http_status = 422
    error_code = "VALIDATION_ERROR"


class InvalidStateTransitionError(ValidationError):
    error_code = "INVALID_STATE_TRANSITION"

    def __init__(self, current: str, requested: str) -> None:
        super().__init__(
            f"Cannot transition from '{current}' to '{requested}'."
        )


class AuthenticationError(ControlPlaneError):
    http_status = 401
    error_code = "AUTHENTICATION_FAILED"


class AuthorizationError(ControlPlaneError):
    http_status = 403
    error_code = "FORBIDDEN"