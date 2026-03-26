"""
app/api/v1/endpoints/platform.py

Platform utility endpoints:
  - /auth/token  — issues JWT tokens for API exploration
  - /health      — liveness + readiness check
  - /metrics     — basic Prometheus-style counters
"""

from __future__ import annotations

import time
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import PlainTextResponse

from app.core.config import Settings, get_settings
from app.core.security import create_access_token
from app.schemas.auth import TokenRequest, TokenResponse

router = APIRouter(tags=["Platform"])

# Simple in-process counters (swap for Prometheus client in production).
_COUNTERS: dict[str, int] = {
    "requests_total": 0,
    "models_registered": 0,
    "deployments_created": 0,
}
_START_TIME = time.time()


@router.post(
    "/auth/token",
    response_model=TokenResponse,
    summary="Issue an access token",
    description=(
        "Returns a signed JWT for API exploration. "
        "Set role='admin' for write access, role='viewer' for read-only. "
        "In production this endpoint would validate credentials against a user store."
    ),
)
def issue_token(
    body: TokenRequest,
    settings: Annotated[Settings, Depends(get_settings)],
) -> TokenResponse:
    token = create_access_token(
        subject=body.username,
        role=body.role,
        settings=settings,
    )
    return TokenResponse(
        access_token=token,
        expires_in=settings.access_token_expire_minutes * 60,
    )


@router.get(
    "/health",
    summary="Health check",
    description="Returns liveness and readiness status. Used by load balancers and orchestrators.",
)
def health_check(settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    return {
        "status": "healthy",
        "service": settings.app_name,
        "version": settings.app_version,
        "uptime_seconds": round(time.time() - _START_TIME, 2),
    }


@router.get(
    "/metrics",
    response_class=PlainTextResponse,
    summary="Prometheus-style metrics",
    description="Exposes basic counters in Prometheus text exposition format.",
)
def metrics() -> str:
    lines = [
        "# HELP inference_control_plane_requests_total Total API requests processed",
        "# TYPE inference_control_plane_requests_total counter",
        f'inference_control_plane_requests_total {_COUNTERS["requests_total"]}',
        "",
        "# HELP inference_control_plane_models_registered Total models registered",
        "# TYPE inference_control_plane_models_registered counter",
        f'inference_control_plane_models_registered {_COUNTERS["models_registered"]}',
        "",
        "# HELP inference_control_plane_deployments_created Total deployments created",
        "# TYPE inference_control_plane_deployments_created counter",
        f'inference_control_plane_deployments_created {_COUNTERS["deployments_created"]}',
        "",
        "# HELP inference_control_plane_uptime_seconds Seconds since process start",
        "# TYPE inference_control_plane_uptime_seconds gauge",
        f"inference_control_plane_uptime_seconds {round(time.time() - _START_TIME, 2)}",
    ]
    return "\n".join(lines)