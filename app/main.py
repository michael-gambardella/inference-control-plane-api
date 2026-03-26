"""
app/main.py

Application factory for the Inference Control Plane API.

Responsibilities of this module:
  - Create and configure the FastAPI instance.
  - Register global exception handlers (domain errors → HTTP responses).
  - Register middleware (request logging, correlation IDs).
  - Mount all routers under their versioned prefixes.
  - Wire the shared InMemoryRepository into both services via DI overrides.

Keeping all wiring here means individual modules stay free of global state
and are independently testable by injecting test doubles.
"""

from __future__ import annotations

import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.deps import get_deployment_service, get_model_service
from app.api.v1.endpoints import deployments, models, platform
from app.core.config import get_settings
from app.core.exceptions import ControlPlaneError
from app.db.repository import InMemoryRepository
from app.services.deployment_service import DeploymentService
from app.services.model_service import ModelService

# ─── Logging ──────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format='{"time": "%(asctime)s", "level": "%(levelname)s", "message": "%(message)s"}',
)
logger = logging.getLogger("inference_control_plane")

# ─── Shared repository ────────────────────────────────────────────────────────
# Single repo instance shared across both services, simulating a shared DB.

_repo = InMemoryRepository()
_model_service = ModelService(_repo)
_deployment_service = DeploymentService(_repo)

# ─── Application factory ──────────────────────────────────────────────────────

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Control plane API for managing AI inference model registrations "
        "and deployment lifecycles.\n\n"
        "**Quick start:**\n"
        "1. `POST /auth/token` with `{\"username\": \"you\", \"password\": \"x\", \"role\": \"admin\"}`\n"
        "2. Click **Authorize** and paste the returned `access_token`\n"
        "3. Explore `/api/v1/models` and `/api/v1/deployments`"
    ),
    docs_url="/docs",
    redoc_url="/redoc",
)

# ─── CORS ─────────────────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Request logging middleware ───────────────────────────────────────────────


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Log every request with method, path, status, latency, and correlation ID."""
    correlation_id = request.headers.get("X-Correlation-ID", str(uuid.uuid4()))
    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = round((time.perf_counter() - start) * 1000, 2)
    logger.info(
        "%s %s → %d (%.2fms) corr=%s",
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
        correlation_id,
    )
    response.headers["X-Correlation-ID"] = correlation_id
    return response


# ─── Global exception handlers ────────────────────────────────────────────────


@app.exception_handler(ControlPlaneError)
async def handle_domain_error(_request: Request, exc: ControlPlaneError) -> JSONResponse:
    """Convert any ControlPlaneError into a consistent JSON error envelope."""
    return JSONResponse(
        status_code=exc.http_status,
        content={"error": exc.error_code, "detail": exc.detail},
    )


@app.exception_handler(Exception)
async def handle_unexpected(_request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled exception: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"error": "INTERNAL_ERROR", "detail": "An unexpected error occurred."},
    )


# ─── DI overrides ─────────────────────────────────────────────────────────────
# Override the factory functions (not the service classes) so the shared repo
# is injected into every request handler.

app.dependency_overrides[get_model_service] = lambda: _model_service
app.dependency_overrides[get_deployment_service] = lambda: _deployment_service

# ─── Routers ──────────────────────────────────────────────────────────────────

app.include_router(platform.router)
app.include_router(models.router, prefix=settings.api_v1_prefix)
app.include_router(deployments.router, prefix=settings.api_v1_prefix)