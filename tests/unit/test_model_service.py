"""
tests/unit/test_model_service.py

Unit tests for ModelService business logic.
Uses the InMemoryRepository directly — no HTTP layer involved.
"""

import pytest

from app.core.exceptions import (
    InvalidStateTransitionError,
    ModelAlreadyExistsError,
    ModelNotFoundError,
)
from app.db.repository import InMemoryRepository
from app.models.domain import ModelStatus
from app.schemas.models import ModelCreate, ModelUpdate, ResourceConfigSchema
from app.services.model_service import ModelService


# ── Fixtures ──────────────────────────────────────────────────────────────────


@pytest.fixture
def svc():
    return ModelService(InMemoryRepository())


def _create_payload(name="llama-3-8b", version="1.0.0") -> ModelCreate:
    return ModelCreate(
        name=name,
        version=version,
        framework="pytorch",
        artifact_uri="s3://bucket/model",
        resource_config=ResourceConfigSchema(
            gpu_memory_gb=16.0,
            cpu_cores=4,
            max_replicas=2,
            timeout_seconds=30,
        ),
        description="A test model",
        tags={"env": "test"},
    )


# ── register ──────────────────────────────────────────────────────────────────


class TestRegister:
    def test_returns_model_with_generated_id(self, svc):
        model = svc.register(_create_payload(), owner="alice")
        assert model.id.startswith("mdl_")
        assert model.name == "llama-3-8b"
        assert model.version == "1.0.0"
        assert model.owner == "alice"
        assert model.status == ModelStatus.ACTIVE

    def test_tags_are_stored(self, svc):
        model = svc.register(_create_payload(), owner="alice")
        assert model.tags == {"env": "test"}

    def test_duplicate_name_version_raises(self, svc):
        svc.register(_create_payload(), owner="alice")
        with pytest.raises(ModelAlreadyExistsError):
            svc.register(_create_payload(), owner="bob")

    def test_same_name_different_version_is_allowed(self, svc):
        svc.register(_create_payload(version="1.0.0"), owner="alice")
        m2 = svc.register(_create_payload(version="2.0.0"), owner="alice")
        assert m2.version == "2.0.0"


# ── get ───────────────────────────────────────────────────────────────────────


class TestGet:
    def test_returns_registered_model(self, svc):
        created = svc.register(_create_payload(), owner="alice")
        fetched = svc.get(created.id)
        assert fetched.id == created.id

    def test_unknown_id_raises(self, svc):
        with pytest.raises(ModelNotFoundError):
            svc.get("mdl_nonexistent")


# ── list ──────────────────────────────────────────────────────────────────────


class TestList:
    def test_empty_repo(self, svc):
        items, total = svc.list(page=1, page_size=10, status_filter=None)
        assert items == []
        assert total == 0

    def test_returns_all_models(self, svc):
        svc.register(_create_payload(version="1.0.0"), owner="alice")
        svc.register(_create_payload(version="2.0.0"), owner="alice")
        items, total = svc.list(page=1, page_size=10, status_filter=None)
        assert total == 2
        assert len(items) == 2

    def test_pagination(self, svc):
        for i in range(5):
            svc.register(_create_payload(version=f"1.{i}.0"), owner="alice")
        page1, total = svc.list(page=1, page_size=3, status_filter=None)
        page2, _ = svc.list(page=2, page_size=3, status_filter=None)
        assert total == 5
        assert len(page1) == 3
        assert len(page2) == 2

    def test_status_filter(self, svc):
        m = svc.register(_create_payload(version="1.0.0"), owner="alice")
        svc.register(_create_payload(version="2.0.0"), owner="alice")
        # Deprecate one model by directly mutating via service update
        svc.update(m.id, ModelUpdate(status=ModelStatus.DEPRECATED))

        active, _ = svc.list(page=1, page_size=10, status_filter="active")
        deprecated, _ = svc.list(page=1, page_size=10, status_filter="deprecated")
        assert len(active) == 1
        assert len(deprecated) == 1


# ── update ────────────────────────────────────────────────────────────────────


class TestUpdate:
    def test_update_description(self, svc):
        m = svc.register(_create_payload(), owner="alice")
        updated = svc.update(m.id, ModelUpdate(description="new desc"))
        assert updated.description == "new desc"

    def test_update_tags(self, svc):
        m = svc.register(_create_payload(), owner="alice")
        updated = svc.update(m.id, ModelUpdate(tags={"version": "stable"}))
        assert updated.tags == {"version": "stable"}

    def test_update_resource_config(self, svc):
        m = svc.register(_create_payload(), owner="alice")
        new_cfg = ResourceConfigSchema(
            gpu_memory_gb=32.0, cpu_cores=8, max_replicas=4, timeout_seconds=60
        )
        updated = svc.update(m.id, ModelUpdate(resource_config=new_cfg))
        assert updated.resource_config.gpu_memory_gb == 32.0

    def test_valid_status_transition(self, svc):
        m = svc.register(_create_payload(), owner="alice")
        updated = svc.update(m.id, ModelUpdate(status=ModelStatus.DEPRECATED))
        assert updated.status == ModelStatus.DEPRECATED

    def test_invalid_status_transition_raises(self, svc):
        m = svc.register(_create_payload(), owner="alice")
        with pytest.raises(InvalidStateTransitionError):
            svc.update(m.id, ModelUpdate(status=ModelStatus.ARCHIVED))

    def test_update_nonexistent_raises(self, svc):
        with pytest.raises(ModelNotFoundError):
            svc.update("mdl_ghost", ModelUpdate(description="x"))


# ── delete ────────────────────────────────────────────────────────────────────


class TestDelete:
    def test_delete_removes_model(self, svc):
        m = svc.register(_create_payload(), owner="alice")
        svc.delete(m.id)
        with pytest.raises(ModelNotFoundError):
            svc.get(m.id)

    def test_delete_nonexistent_raises(self, svc):
        with pytest.raises(ModelNotFoundError):
            svc.delete("mdl_ghost")
