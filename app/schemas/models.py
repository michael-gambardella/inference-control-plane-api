"""
app/schemas/models.py

Pydantic v2 request/response schemas for the /models resource.

These are deliberately separate from app/models/domain.py so that
API versioning changes (renaming a field, adding a new response field)
never require touching business logic.

Naming convention:
  ModelCreate  — POST body
  ModelUpdate  — PATCH body (all fields optional)
  ModelOut     — response body
  ModelListOut — paginated list response
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.models.domain import ModelFramework, ModelStatus


class ResourceConfigSchema(BaseModel):
    model_config = {"from_attributes": True}

    gpu_memory_gb: float = Field(gt=0, examples=[16.0])
    cpu_cores: int = Field(gt=0, le=256, examples=[8])
    max_replicas: int = Field(gt=0, le=500, examples=[4])
    timeout_seconds: int = Field(gt=0, le=600, examples=[30])


class ModelCreate(BaseModel):
    """Request body for registering a new model."""

    name: str = Field(
        min_length=1,
        max_length=64,
        pattern=r"^[a-z0-9][a-z0-9\-]*[a-z0-9]$",
        examples=["llama-3-8b"],
        description="Lowercase slug: letters, digits, hyphens. Must start and end with alphanumeric.",
    )
    version: str = Field(
        min_length=1,
        max_length=32,
        examples=["1.0.0"],
        description="Semantic version string (e.g. 1.0.0).",
    )
    framework: ModelFramework
    artifact_uri: str = Field(
        min_length=1,
        examples=["s3://my-bucket/models/llama-3-8b/v1.0.0/"],
        description="URI pointing to the stored model artifact.",
    )
    resource_config: ResourceConfigSchema
    description: str = Field(default="", max_length=1024)
    tags: dict[str, str] = Field(default_factory=dict)


class ModelUpdate(BaseModel):
    """
    PATCH body — all fields optional, at least one required.
    Only the provided fields are applied; omitted fields are unchanged.
    """

    description: str | None = Field(default=None, max_length=1024)
    resource_config: ResourceConfigSchema | None = None
    status: ModelStatus | None = None
    tags: dict[str, str] | None = None

    @field_validator("*", mode="before")
    @classmethod
    def at_least_one(cls, v: object) -> object:  # noqa: N805
        return v

    def model_post_init(self, __context: object) -> None:
        if all(v is None for v in self.model_dump().values()):
            raise ValueError("At least one field must be provided in a PATCH request.")


class ModelOut(BaseModel):
    """Full model record returned to API callers."""

    id: str
    name: str
    version: str
    framework: ModelFramework
    artifact_uri: str
    resource_config: ResourceConfigSchema
    status: ModelStatus
    description: str
    owner: str
    created_at: datetime
    updated_at: datetime
    tags: dict[str, str]

    model_config = {"from_attributes": True}


class ModelListOut(BaseModel):
    """Paginated list of models."""

    items: list[ModelOut]
    total: int
    page: int
    page_size: int