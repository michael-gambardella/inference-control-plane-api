"""
app/models/domain.py

Internal domain objects for the Inference Control Plane.

These are plain Python dataclasses — they carry zero HTTP, ORM, or
serialization concerns. The service layer works exclusively with these
types. Adapters (routers, repositories) translate to/from them.

This separation means:
  - Business logic is independently unit-testable (no HTTP setup needed).
  - API schema changes (e.g. a v2 rename) don't touch service logic.
  - Storage can be swapped (e.g. in-memory → Postgres) without touching services.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum


# ─── Enums ────────────────────────────────────────────────────────────────────


class ModelFramework(str, Enum):
    PYTORCH = "pytorch"
    TENSORFLOW = "tensorflow"
    ONNX = "onnx"
    CUSTOM = "custom"


class ModelStatus(str, Enum):
    ACTIVE = "active"
    DEPRECATED = "deprecated"
    ARCHIVED = "archived"


class DeploymentStatus(str, Enum):
    PENDING = "pending"
    PROVISIONING = "provisioning"
    RUNNING = "running"
    FAILED = "failed"
    TERMINATED = "terminated"


# ─── Domain objects ───────────────────────────────────────────────────────────


@dataclass
class ResourceConfig:
    """Hardware resources allocated to a model deployment."""

    gpu_memory_gb: float
    cpu_cores: int
    max_replicas: int
    timeout_seconds: int


@dataclass
class Model:
    """
    A registered inference model in the control plane registry.

    Invariants enforced here (not in the HTTP layer):
    - Status transitions follow a DAG: ACTIVE → DEPRECATED → ARCHIVED.
    - id and created_at are set at creation and never mutated.
    """

    id: str
    name: str
    version: str
    framework: ModelFramework
    artifact_uri: str
    resource_config: ResourceConfig
    status: ModelStatus
    description: str
    owner: str
    created_at: datetime
    updated_at: datetime
    tags: dict[str, str] = field(default_factory=dict)

    # Valid status transitions (DAG enforced in domain, not in the router).
    _TRANSITIONS: dict[ModelStatus, set[ModelStatus]] = field(
        default_factory=lambda: {
            ModelStatus.ACTIVE: {ModelStatus.DEPRECATED},
            ModelStatus.DEPRECATED: {ModelStatus.ARCHIVED},
            ModelStatus.ARCHIVED: set(),
        },
        repr=False,
    )

    def transition_status(self, new_status: ModelStatus) -> None:
        """
        Advance the model to a new status, enforcing the transition DAG.

        Raises:
            ValueError: If the transition is not permitted from the current state.
        """
        allowed = self._TRANSITIONS.get(self.status, set())
        if new_status not in allowed:
            allowed_str = [s.value for s in allowed] or ["none (terminal)"]
            raise ValueError(
                f"Cannot transition model from '{self.status}' to '{new_status}'. "
                f"Allowed: {allowed_str}."
            )
        self.status = new_status
        self.updated_at = datetime.now(tz=timezone.utc)


@dataclass
class Deployment:
    """
    A running instance of a model on the inference platform.

    Status transitions mirror a real provisioning lifecycle:
    PENDING → PROVISIONING → RUNNING (success) or FAILED (error)
    RUNNING → TERMINATED (graceful shutdown)
    """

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

    _TRANSITIONS: dict[DeploymentStatus, set[DeploymentStatus]] = field(
        default_factory=lambda: {
            DeploymentStatus.PENDING: {DeploymentStatus.PROVISIONING, DeploymentStatus.FAILED},
            DeploymentStatus.PROVISIONING: {DeploymentStatus.RUNNING, DeploymentStatus.FAILED},
            DeploymentStatus.RUNNING: {DeploymentStatus.TERMINATED},
            DeploymentStatus.FAILED: set(),
            DeploymentStatus.TERMINATED: set(),
        },
        repr=False,
    )

    def transition_status(self, new_status: DeploymentStatus, message: str = "") -> None:
        """
        Advance the deployment to a new status, enforcing the state machine.

        Raises:
            ValueError: If the requested transition is not valid from the current state.
        """
        allowed = self._TRANSITIONS.get(self.status, set())
        if new_status not in allowed:
            allowed_str = [s.value for s in allowed] or ["none (terminal)"]
            raise ValueError(
                f"Cannot transition deployment from '{self.status}' to '{new_status}'. "
                f"Allowed: {allowed_str}."
            )
        self.status = new_status
        self.status_message = message
        self.updated_at = datetime.now(tz=timezone.utc)


@dataclass
class ApiKey:
    """
    A bearer key granting programmatic access to the control plane.

    The raw key value is only available at creation time.
    Stored records hold only the key_prefix (for display) and key_hash
    (for validation), never the plaintext key.
    """

    id: str
    name: str
    owner: str
    key_prefix: str    # First 8 chars of the raw key, shown in listings.
    key_hash: str      # bcrypt hash of the full raw key, used for verification.
    scopes: list[str]
    is_active: bool
    created_at: datetime
    last_used_at: datetime | None = None