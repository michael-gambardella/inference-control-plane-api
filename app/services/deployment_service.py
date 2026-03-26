"""
app/services/deployment_service.py

Business logic for the deployment lifecycle resource.

Responsibilities:
  - Validate that the referenced model exists before creating a deployment.
  - Enforce the deployment status state machine (via the domain object).
  - Assign IDs and timestamps.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from app.core.exceptions import (
    DeploymentNotFoundError,
    InvalidStateTransitionError,
    ModelNotFoundError,
)
from app.db.repository import InMemoryRepository
from app.models.domain import Deployment, DeploymentStatus
from app.schemas.deployments import DeploymentCreate, DeploymentStatusUpdate


class DeploymentService:
    def __init__(self, repo: InMemoryRepository) -> None:
        self._repo = repo

    def create(self, data: DeploymentCreate, owner: str) -> Deployment:
        """
        Create a new deployment for a registered model.

        Raises:
            ModelNotFoundError: If the referenced model_id does not exist.
        """
        model = self._repo.get_model(data.model_id)
        if model is None:
            raise ModelNotFoundError(data.model_id)

        now = datetime.now(tz=timezone.utc)
        deployment = Deployment(
            id=f"dep_{uuid.uuid4().hex[:12]}",
            model_id=model.id,
            model_version=model.version,
            region=data.region,
            replica_count=data.replica_count,
            status=DeploymentStatus.PENDING,
            status_message="Deployment queued.",
            owner=owner,
            created_at=now,
            updated_at=now,
        )
        return self._repo.save_deployment(deployment)

    def get(self, deployment_id: str) -> Deployment:
        """
        Retrieve a deployment by ID.

        Raises:
            DeploymentNotFoundError: If the deployment does not exist.
        """
        dep = self._repo.get_deployment(deployment_id)
        if dep is None:
            raise DeploymentNotFoundError(deployment_id)
        return dep

    def list(
        self,
        *,
        model_id: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[Deployment], int]:
        """Return a filtered, paginated list of deployments."""
        return self._repo.list_deployments(
            model_id=model_id,
            page=page,
            page_size=page_size,
        )

    def update_status(
        self,
        deployment_id: str,
        data: DeploymentStatusUpdate,
    ) -> Deployment:
        """
        Advance a deployment's status through the state machine.

        Raises:
            DeploymentNotFoundError:     If the deployment does not exist.
            InvalidStateTransitionError: If the requested transition is not valid.
        """
        dep = self.get(deployment_id)
        try:
            dep.transition_status(DeploymentStatus(data.status), data.message)
        except ValueError as exc:
            raise InvalidStateTransitionError(dep.status, data.status) from exc
        return self._repo.save_deployment(dep)