"""
app/api/v1/endpoints/models.py

Route handlers for the /models resource.

Route handlers are intentionally thin — they:
  1. Extract and validate the request (Pydantic does this automatically).
  2. Delegate to the service layer.
  3. Map domain objects to response schemas.
  4. Return the appropriate HTTP status code.

No business logic lives here. Error mapping is handled globally in main.py.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.v1.deps import get_model_service
from app.core.security import AdminUser, CurrentUser
from app.schemas.models import ModelCreate, ModelListOut, ModelOut, ModelUpdate
from app.services.model_service import ModelService

router = APIRouter(prefix="/models", tags=["Models"])

ServiceDep = Annotated[ModelService, Depends(get_model_service)]


def _to_out(model) -> ModelOut:
    """Map a domain Model to its API response schema."""
    return ModelOut(
        id=model.id,
        name=model.name,
        version=model.version,
        framework=model.framework,
        artifact_uri=model.artifact_uri,
        resource_config=model.resource_config,
        status=model.status,
        description=model.description,
        owner=model.owner,
        created_at=model.created_at,
        updated_at=model.updated_at,
        tags=model.tags,
    )


@router.get(
    "",
    response_model=ModelListOut,
    summary="List registered models",
    description="Returns a paginated list of models. Supports filtering by status.",
)
def list_models(
    user: CurrentUser,
    service: ServiceDep,
    page: int = Query(default=1, ge=1, description="1-based page number."),
    page_size: int = Query(default=20, ge=1, le=100),
    status: str | None = Query(default=None, description="Filter by model status."),
) -> ModelListOut:
    models, total = service.list(page=page, page_size=page_size, status_filter=status)
    return ModelListOut(
        items=[_to_out(m) for m in models],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "",
    response_model=ModelOut,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new model",
    description="Registers a model artifact in the control plane. Requires admin role.",
)
def register_model(
    payload: ModelCreate,
    user: AdminUser,
    service: ServiceDep,
) -> ModelOut:
    model = service.register(payload, owner=user.sub)
    return _to_out(model)


@router.get(
    "/{model_id}",
    response_model=ModelOut,
    summary="Get a model by ID",
)
def get_model(
    model_id: str,
    user: CurrentUser,
    service: ServiceDep,
) -> ModelOut:
    return _to_out(service.get(model_id))


@router.patch(
    "/{model_id}",
    response_model=ModelOut,
    summary="Update a model",
    description="Partially updates a model record. Requires admin role.",
)
def update_model(
    model_id: str,
    payload: ModelUpdate,
    user: AdminUser,
    service: ServiceDep,
) -> ModelOut:
    return _to_out(service.update(model_id, payload))


@router.delete(
    "/{model_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    summary="Delete a model",
    description="Permanently removes a model from the registry. Requires admin role.",
)
def delete_model(
    model_id: str,
    user: AdminUser,
    service: ServiceDep,
) -> None:
    service.delete(model_id)