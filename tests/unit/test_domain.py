"""
tests/unit/test_domain.py

Tests for the domain-layer state machines in Model and Deployment.
These run with zero infrastructure — no HTTP, no repo, no services.
"""

import pytest
from datetime import datetime, timezone

from app.models.domain import (
    Deployment,
    DeploymentStatus,
    Model,
    ModelFramework,
    ModelStatus,
    ResourceConfig,
)


# ── Helpers ───────────────────────────────────────────────────────────────────


def make_model(status: ModelStatus = ModelStatus.ACTIVE) -> Model:
    now = datetime.now(tz=timezone.utc)
    m = Model(
        id="mdl_test",
        name="test-model",
        version="1.0.0",
        framework=ModelFramework.PYTORCH,
        artifact_uri="s3://bucket/model",
        resource_config=ResourceConfig(
            gpu_memory_gb=8.0,
            cpu_cores=2,
            max_replicas=1,
            timeout_seconds=30,
        ),
        status=status,
        description="",
        owner="tester",
        created_at=now,
        updated_at=now,
    )
    return m


def make_deployment(status: DeploymentStatus = DeploymentStatus.PENDING) -> Deployment:
    now = datetime.now(tz=timezone.utc)
    return Deployment(
        id="dep_test",
        model_id="mdl_test",
        model_version="1.0.0",
        region="us-east-1",
        replica_count=1,
        status=status,
        status_message="",
        owner="tester",
        created_at=now,
        updated_at=now,
    )


# ── Model status transitions ───────────────────────────────────────────────────


class TestModelTransitions:
    def test_active_to_deprecated(self):
        m = make_model(ModelStatus.ACTIVE)
        m.transition_status(ModelStatus.DEPRECATED)
        assert m.status == ModelStatus.DEPRECATED

    def test_deprecated_to_archived(self):
        m = make_model(ModelStatus.DEPRECATED)
        m.transition_status(ModelStatus.ARCHIVED)
        assert m.status == ModelStatus.ARCHIVED

    def test_transition_updates_updated_at(self):
        m = make_model(ModelStatus.ACTIVE)
        before = m.updated_at
        m.transition_status(ModelStatus.DEPRECATED)
        assert m.updated_at >= before

    def test_active_to_archived_is_invalid(self):
        m = make_model(ModelStatus.ACTIVE)
        with pytest.raises(ValueError, match="Cannot transition"):
            m.transition_status(ModelStatus.ARCHIVED)

    def test_archived_is_terminal(self):
        m = make_model(ModelStatus.ARCHIVED)
        with pytest.raises(ValueError, match="Cannot transition"):
            m.transition_status(ModelStatus.ACTIVE)

    def test_deprecated_to_active_is_invalid(self):
        m = make_model(ModelStatus.DEPRECATED)
        with pytest.raises(ValueError, match="Cannot transition"):
            m.transition_status(ModelStatus.ACTIVE)

    def test_same_status_is_invalid(self):
        m = make_model(ModelStatus.ACTIVE)
        with pytest.raises(ValueError):
            m.transition_status(ModelStatus.ACTIVE)


# ── Deployment status transitions ─────────────────────────────────────────────


class TestDeploymentTransitions:
    def test_pending_to_provisioning(self):
        d = make_deployment(DeploymentStatus.PENDING)
        d.transition_status(DeploymentStatus.PROVISIONING)
        assert d.status == DeploymentStatus.PROVISIONING

    def test_pending_to_failed(self):
        d = make_deployment(DeploymentStatus.PENDING)
        d.transition_status(DeploymentStatus.FAILED, "launch error")
        assert d.status == DeploymentStatus.FAILED
        assert d.status_message == "launch error"

    def test_provisioning_to_running(self):
        d = make_deployment(DeploymentStatus.PROVISIONING)
        d.transition_status(DeploymentStatus.RUNNING)
        assert d.status == DeploymentStatus.RUNNING

    def test_provisioning_to_failed(self):
        d = make_deployment(DeploymentStatus.PROVISIONING)
        d.transition_status(DeploymentStatus.FAILED, "OOM")
        assert d.status == DeploymentStatus.FAILED

    def test_running_to_terminated(self):
        d = make_deployment(DeploymentStatus.RUNNING)
        d.transition_status(DeploymentStatus.TERMINATED)
        assert d.status == DeploymentStatus.TERMINATED

    def test_transition_updates_updated_at(self):
        d = make_deployment(DeploymentStatus.PENDING)
        before = d.updated_at
        d.transition_status(DeploymentStatus.PROVISIONING)
        assert d.updated_at >= before

    def test_failed_is_terminal(self):
        d = make_deployment(DeploymentStatus.FAILED)
        with pytest.raises(ValueError, match="Cannot transition"):
            d.transition_status(DeploymentStatus.PENDING)

    def test_terminated_is_terminal(self):
        d = make_deployment(DeploymentStatus.TERMINATED)
        with pytest.raises(ValueError, match="Cannot transition"):
            d.transition_status(DeploymentStatus.RUNNING)

    def test_pending_to_running_skips_provisioning(self):
        d = make_deployment(DeploymentStatus.PENDING)
        with pytest.raises(ValueError, match="Cannot transition"):
            d.transition_status(DeploymentStatus.RUNNING)

    def test_running_to_failed_is_invalid(self):
        """RUNNING → FAILED is intentionally not in the state machine."""
        d = make_deployment(DeploymentStatus.RUNNING)
        with pytest.raises(ValueError, match="Cannot transition"):
            d.transition_status(DeploymentStatus.FAILED)
