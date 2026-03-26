"""
app/api/v1/deps.py

FastAPI dependency provider functions for service-layer injection.

These functions act as the seam between FastAPI's DI system and the
service layer. main.py overrides them at startup to inject the shared
repository-backed instances. During testing, they can be overridden
independently per test to inject mocks or fresh in-memory instances.
"""

from app.services.deployment_service import DeploymentService
from app.services.model_service import ModelService
from app.db.repository import InMemoryRepository


def get_model_service() -> ModelService:
    """
    Default factory — returns a service backed by a fresh empty repo.
    Overridden in main.py with the shared production instance.
    """
    return ModelService(InMemoryRepository())


def get_deployment_service() -> DeploymentService:
    """
    Default factory — returns a service backed by a fresh empty repo.
    Overridden in main.py with the shared production instance.
    """
    return DeploymentService(InMemoryRepository())