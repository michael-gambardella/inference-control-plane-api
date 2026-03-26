"""
app/api/v1/endpoints/deployments.py

Route handlers for the /deployments resource.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.v1.deps import get_deployment_service
from app.core.security import AdminUser, CurrentUser
from app.schemas.deployments import (
    DeploymentCreate,
    DeploymentListOut,
    DeploymentOut,
    DeploymentStatusUpdate,
)
from app.services.deployment_service import DeploymentService

router = APIRouter(prefix="/deployments", tags=["Deployments"])

ServiceDep = Annotated[DeploymentService, Depends(get_deployment_service)]


def _to_out(dep) -> DeploymentOut:
    return DeploymentOut(
        id=dep.id,
        model_id=dep.model_id,
        model_version=dep.model_version,
        region=dep.region,
        replica_count=dep.replica_count,
        status=dep.status,
        status_message=dep.status_message,
        owner=dep.owner,
        created_at=dep.created_at,
        updated_at=dep.updated_at,
    )


@router.get(
    "",
    response_model=DeploymentListOut,
    summary="List deployments",
    description="Returns deployments, optionally filtered by model_id.",
)
def list_deployments(
    user: CurrentUser,
    service: ServiceDep,
    model_id: str | None = Query(default=None, description="Filter by model ID."),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> DeploymentListOut:
    deps, total = service.list(model_id=model_id, page=page, page_size=page_size)
    return DeploymentListOut(items=[_to_out(d) for d in deps], total=total)


@router.post(
    "",
    response_model=DeploymentOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a deployment",
    description="Creates a new deployment for a registered model. Requires admin role.",
)
def create_deployment(
    payload: DeploymentCreate,
    user: AdminUser,
    service: ServiceDep,
) -> DeploymentOut:
    return _to_out(service.create(payload, owner=user.sub))


@router.get(
    "/{deployment_id}",
    response_model=DeploymentOut,
    summary="Get a deployment by ID",
)
def get_deployment(
    deployment_id: str,
    user: CurrentUser,
    service: ServiceDep,
) -> DeploymentOut:
    return _to_out(service.get(deployment_id))


@router.patch(
    "/{deployment_id}/status",
    response_model=DeploymentOut,
    summary="Update deployment status",
    description=(
        "Advances a deployment through its status state machine. "
        "Valid transitions: PENDING→PROVISIONING→RUNNING→TERMINATED "
        "or any state→FAILED. Requires admin role."
    ),
)
def update_deployment_status(
    deployment_id: str,
    payload: DeploymentStatusUpdate,
    user: AdminUser,
    service: ServiceDep,
) -> DeploymentOut:
    return _to_out(service.update_status(deployment_id, payload))