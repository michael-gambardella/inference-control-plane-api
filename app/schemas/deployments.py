"""
app/schemas/deployments.py

Pydantic v2 request/response schemas for the /deployments resource.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.models.domain import DeploymentStatus


class DeploymentCreate(BaseModel):
    """Request body for creating a new deployment."""

    model_id: str = Field(description="ID of the registered model to deploy.")
    region: str = Field(
        min_length=1,
        max_length=64,
        examples=["us-east-1"],
        description="Target infrastructure region.",
    )
    replica_count: int = Field(
        gt=0,
        le=50,
        examples=[2],
        description="Number of model replicas to provision.",
    )


class DeploymentStatusUpdate(BaseModel):
    """Request body for advancing a deployment's status."""

    status: DeploymentStatus
    message: str = Field(
        default="",
        max_length=512,
        description="Optional message (e.g. failure reason, progress note).",
    )


class DeploymentOut(BaseModel):
    """Full deployment record returned to callers."""

    id: str
    model_id: str
    model_version: str
    region: str
    replica_count: int
    status: DeploymentStatus
    status_message: str
    owner: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class DeploymentListOut(BaseModel):
    """List of deployment records."""

    items: list[DeploymentOut]
    total: int