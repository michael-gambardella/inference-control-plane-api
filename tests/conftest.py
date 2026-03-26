"""
tests/conftest.py

Shared fixtures for the entire test suite.

Each test gets:
  - A fresh InMemoryRepository (no state bleeds between tests)
  - A TestClient whose DI overrides point at that isolated repo
  - Pre-built Authorization header dicts for admin and viewer roles
"""

import pytest
from fastapi.testclient import TestClient

from app.api.v1.deps import get_deployment_service, get_model_service
from app.core.config import get_settings
from app.core.security import create_access_token
from app.db.repository import InMemoryRepository
from app.main import app
from app.services.deployment_service import DeploymentService
from app.services.model_service import ModelService

_settings = get_settings()

# Module-level tokens — created once, reused across every test.
ADMIN_HEADERS = {
    "Authorization": f"Bearer {create_access_token('admin-user', 'admin', _settings)}"
}
VIEWER_HEADERS = {
    "Authorization": f"Bearer {create_access_token('viewer-user', 'viewer', _settings)}"
}

# A valid model creation payload reused in multiple tests.
MODEL_PAYLOAD = {
    "name": "llama-3-8b",
    "version": "1.0.0",
    "framework": "pytorch",
    "artifact_uri": "s3://bucket/models/llama-3-8b/v1",
    "resource_config": {
        "gpu_memory_gb": 16.0,
        "cpu_cores": 4,
        "max_replicas": 2,
        "timeout_seconds": 30,
    },
    "description": "Test model",
    "tags": {"env": "test"},
}


@pytest.fixture
def repo():
    """Fresh in-memory repository — isolated per test."""
    return InMemoryRepository()


@pytest.fixture
def model_svc(repo):
    return ModelService(repo)


@pytest.fixture
def deployment_svc(repo):
    return DeploymentService(repo)


@pytest.fixture
def client(model_svc, deployment_svc):
    """
    TestClient with DI overrides pointing at the per-test services.
    Restores whatever overrides existed before the test after teardown.
    """
    original = dict(app.dependency_overrides)
    app.dependency_overrides[get_model_service] = lambda: model_svc
    app.dependency_overrides[get_deployment_service] = lambda: deployment_svc
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    app.dependency_overrides.update(original)
