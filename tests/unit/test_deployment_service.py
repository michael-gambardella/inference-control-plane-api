"""
tests/unit/test_deployment_service.py

Unit tests for DeploymentService business logic.
"""

import pytest

from app.core.exceptions import (
    DeploymentNotFoundError,
    InvalidStateTransitionError,
    ModelNotFoundError,
)
from app.db.repository import InMemoryRepository
from app.models.domain import DeploymentStatus
from app.schemas.deployments import DeploymentCreate, DeploymentStatusUpdate
from app.schemas.models import ModelCreate, ResourceConfigSchema
from app.services.deployment_service import DeploymentService
from app.services.model_service import ModelService


# ── Fixtures ──────────────────────────────────────────────────────────────────


@pytest.fixture
def repo():
    return InMemoryRepository()


@pytest.fixture
def model_svc(repo):
    return ModelService(repo)


@pytest.fixture
def dep_svc(repo):
    return DeploymentService(repo)


@pytest.fixture
def registered_model(model_svc):
    return model_svc.register(
        ModelCreate(
            name="bert-base",
            version="1.0.0",
            framework="pytorch",
            artifact_uri="s3://bucket/bert",
            resource_config=ResourceConfigSchema(
                gpu_memory_gb=8.0,
                cpu_cores=2,
                max_replicas=2,
                timeout_seconds=30,
            ),
        ),
        owner="alice",
    )


def _dep_create(model_id: str) -> DeploymentCreate:
    return DeploymentCreate(model_id=model_id, region="us-east-1", replica_count=2)


# ── create ────────────────────────────────────────────────────────────────────


class TestCreate:
    def test_creates_deployment_in_pending_state(self, dep_svc, registered_model):
        dep = dep_svc.create(_dep_create(registered_model.id), owner="alice")
        assert dep.id.startswith("dep_")
        assert dep.status == DeploymentStatus.PENDING
        assert dep.model_id == registered_model.id
        assert dep.model_version == registered_model.version
        assert dep.owner == "alice"

    def test_unknown_model_raises(self, dep_svc):
        with pytest.raises(ModelNotFoundError):
            dep_svc.create(_dep_create("mdl_ghost"), owner="alice")


# ── get ───────────────────────────────────────────────────────────────────────


class TestGet:
    def test_returns_created_deployment(self, dep_svc, registered_model):
        created = dep_svc.create(_dep_create(registered_model.id), owner="alice")
        fetched = dep_svc.get(created.id)
        assert fetched.id == created.id

    def test_unknown_id_raises(self, dep_svc):
        with pytest.raises(DeploymentNotFoundError):
            dep_svc.get("dep_ghost")


# ── list ──────────────────────────────────────────────────────────────────────


class TestList:
    def test_empty(self, dep_svc):
        items, total = dep_svc.list(model_id=None, page=1, page_size=10)
        assert items == []
        assert total == 0

    def test_returns_all_deployments(self, dep_svc, registered_model):
        dep_svc.create(_dep_create(registered_model.id), owner="alice")
        dep_svc.create(_dep_create(registered_model.id), owner="alice")
        items, total = dep_svc.list(model_id=None, page=1, page_size=10)
        assert total == 2

    def test_filter_by_model_id(self, dep_svc, model_svc, repo):
        # Register a second model
        m2 = model_svc.register(
            ModelCreate(
                name="gpt-2",
                version="1.0.0",
                framework="pytorch",
                artifact_uri="s3://bucket/gpt2",
                resource_config=ResourceConfigSchema(
                    gpu_memory_gb=4.0,
                    cpu_cores=2,
                    max_replicas=1,
                    timeout_seconds=30,
                ),
            ),
            owner="bob",
        )
        # registered_model is not available here — create a fresh one
        m1 = model_svc.register(
            ModelCreate(
                name="bert-base",
                version="2.0.0",
                framework="pytorch",
                artifact_uri="s3://bucket/bert2",
                resource_config=ResourceConfigSchema(
                    gpu_memory_gb=8.0,
                    cpu_cores=2,
                    max_replicas=2,
                    timeout_seconds=30,
                ),
            ),
            owner="alice",
        )
        dep_svc.create(_dep_create(m1.id), owner="alice")
        dep_svc.create(_dep_create(m2.id), owner="bob")

        m1_deps, total = dep_svc.list(model_id=m1.id, page=1, page_size=10)
        assert total == 1
        assert m1_deps[0].model_id == m1.id

    def test_pagination(self, dep_svc, registered_model):
        for _ in range(5):
            dep_svc.create(_dep_create(registered_model.id), owner="alice")
        page1, total = dep_svc.list(model_id=None, page=1, page_size=3)
        page2, _ = dep_svc.list(model_id=None, page=2, page_size=3)
        assert total == 5
        assert len(page1) == 3
        assert len(page2) == 2


# ── update_status ─────────────────────────────────────────────────────────────


class TestUpdateStatus:
    def _advance(self, dep_svc, dep_id, status, message=""):
        return dep_svc.update_status(
            dep_id, DeploymentStatusUpdate(status=status, message=message)
        )

    def test_full_happy_path(self, dep_svc, registered_model):
        dep = dep_svc.create(_dep_create(registered_model.id), owner="alice")
        dep = self._advance(dep_svc, dep.id, DeploymentStatus.PROVISIONING)
        assert dep.status == DeploymentStatus.PROVISIONING
        dep = self._advance(dep_svc, dep.id, DeploymentStatus.RUNNING)
        assert dep.status == DeploymentStatus.RUNNING
        dep = self._advance(dep_svc, dep.id, DeploymentStatus.TERMINATED)
        assert dep.status == DeploymentStatus.TERMINATED

    def test_failure_path(self, dep_svc, registered_model):
        dep = dep_svc.create(_dep_create(registered_model.id), owner="alice")
        dep = self._advance(dep_svc, dep.id, DeploymentStatus.FAILED, "OOM error")
        assert dep.status == DeploymentStatus.FAILED
        assert dep.status_message == "OOM error"

    def test_invalid_transition_raises(self, dep_svc, registered_model):
        dep = dep_svc.create(_dep_create(registered_model.id), owner="alice")
        with pytest.raises(InvalidStateTransitionError):
            self._advance(dep_svc, dep.id, DeploymentStatus.RUNNING)

    def test_nonexistent_deployment_raises(self, dep_svc):
        with pytest.raises(DeploymentNotFoundError):
            self._advance(dep_svc, "dep_ghost", DeploymentStatus.PROVISIONING)
