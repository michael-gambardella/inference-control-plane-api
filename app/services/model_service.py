"""
app/services/model_service.py

Business logic for the model registry resource.

This layer owns:
  - ID generation
  - Uniqueness enforcement
  - Status transition validation (delegates to domain object)
  - Timestamp management

It depends only on the repository interface and domain types.
No FastAPI, no HTTP, no Pydantic — purely testable Python.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from app.core.exceptions import (
    InvalidStateTransitionError,
    ModelAlreadyExistsError,
    ModelNotFoundError,
)
from app.db.repository import InMemoryRepository
from app.models.domain import Model, ModelFramework, ModelStatus, ResourceConfig
from app.schemas.models import ModelCreate, ModelUpdate


class ModelService:
    def __init__(self, repo: InMemoryRepository) -> None:
        self._repo = repo

    def register(self, data: ModelCreate, owner: str) -> Model:
        """
        Register a new model in the control plane.

        Raises:
            ModelAlreadyExistsError: If a model with the same name+version exists.
        """
        if self._repo.get_model_by_name_version(data.name, data.version) is not None:
            raise ModelAlreadyExistsError(data.name, data.version)

        now = datetime.now(tz=timezone.utc)
        model = Model(
            id=f"mdl_{uuid.uuid4().hex[:12]}",
            name=data.name,
            version=data.version,
            framework=ModelFramework(data.framework),
            artifact_uri=data.artifact_uri,
            resource_config=ResourceConfig(
                gpu_memory_gb=data.resource_config.gpu_memory_gb,
                cpu_cores=data.resource_config.cpu_cores,
                max_replicas=data.resource_config.max_replicas,
                timeout_seconds=data.resource_config.timeout_seconds,
            ),
            status=ModelStatus.ACTIVE,
            description=data.description,
            owner=owner,
            created_at=now,
            updated_at=now,
            tags=data.tags,
        )
        return self._repo.save_model(model)

    def get(self, model_id: str) -> Model:
        """
        Retrieve a model by ID.

        Raises:
            ModelNotFoundError: If the model does not exist.
        """
        model = self._repo.get_model(model_id)
        if model is None:
            raise ModelNotFoundError(model_id)
        return model

    def list(
        self,
        *,
        page: int,
        page_size: int,
        status_filter: str | None,
    ) -> tuple[list[Model], int]:
        """Return a paginated list of models and the total count."""
        return self._repo.list_models(
            page=page,
            page_size=page_size,
            status_filter=status_filter,
        )

    def update(self, model_id: str, data: ModelUpdate) -> Model:
        """
        Apply a partial update to a model record.

        Raises:
            ModelNotFoundError:          If the model does not exist.
            InvalidStateTransitionError: If the requested status transition is invalid.
        """
        model = self.get(model_id)

        if data.status is not None and data.status != model.status:
            try:
                model.transition_status(ModelStatus(data.status))
            except ValueError as exc:
                raise InvalidStateTransitionError(
                    model.status, data.status
                ) from exc

        if data.description is not None:
            model.description = data.description
        if data.resource_config is not None:
            model.resource_config = ResourceConfig(
                gpu_memory_gb=data.resource_config.gpu_memory_gb,
                cpu_cores=data.resource_config.cpu_cores,
                max_replicas=data.resource_config.max_replicas,
                timeout_seconds=data.resource_config.timeout_seconds,
            )
        if data.tags is not None:
            model.tags = data.tags

        model.updated_at = datetime.now(tz=timezone.utc)
        return self._repo.save_model(model)

    def delete(self, model_id: str) -> None:
        """
        Remove a model from the registry.

        Raises:
            ModelNotFoundError: If the model does not exist.
        """
        if not self._repo.delete_model(model_id):
            raise ModelNotFoundError(model_id)