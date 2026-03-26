"""
app/db/repository.py

In-memory repository for models, deployments, and API keys.

Design: The service layer depends on this class through constructor
injection (not a global import), so tests can swap in a fresh instance
per test without monkeypatching. A future Postgres backend only needs
to satisfy the same method signatures — no service changes required.

Thread safety: Uses a simple dict; in production replace with an async
ORM session or connection pool. The in-memory store is intentionally
non-persistent so each server restart starts clean, which is fine for
a demo / local dev environment.
"""

from __future__ import annotations

from app.models.domain import ApiKey, Deployment, Model


class InMemoryRepository:
    """Single-tenant in-memory store for all control plane resources."""

    def __init__(self) -> None:
        self._models: dict[str, Model] = {}
        self._deployments: dict[str, Deployment] = {}
        self._api_keys: dict[str, ApiKey] = {}

    # ── Models ─────────────────────────────────────────────────────────────

    def save_model(self, model: Model) -> Model:
        self._models[model.id] = model
        return model

    def get_model(self, model_id: str) -> Model | None:
        return self._models.get(model_id)

    def get_model_by_name_version(self, name: str, version: str) -> Model | None:
        return next(
            (m for m in self._models.values() if m.name == name and m.version == version),
            None,
        )

    def list_models(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        status_filter: str | None = None,
    ) -> tuple[list[Model], int]:
        """
        Return a page of models and the total count.

        Args:
            page:          1-based page index.
            page_size:     Number of records per page.
            status_filter: If provided, only return models with this status.

        Returns:
            Tuple of (page_items, total_count).
        """
        all_models = list(self._models.values())
        if status_filter:
            all_models = [m for m in all_models if m.status == status_filter]
        total = len(all_models)
        start = (page - 1) * page_size
        return all_models[start : start + page_size], total

    def delete_model(self, model_id: str) -> bool:
        """Return True if the model existed and was removed, False otherwise."""
        return self._models.pop(model_id, None) is not None

    # ── Deployments ────────────────────────────────────────────────────────

    def save_deployment(self, deployment: Deployment) -> Deployment:
        self._deployments[deployment.id] = deployment
        return deployment

    def get_deployment(self, deployment_id: str) -> Deployment | None:
        return self._deployments.get(deployment_id)

    def list_deployments(
        self,
        *,
        model_id: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Deployment], int]:
        all_deps = list(self._deployments.values())
        if model_id:
            all_deps = [d for d in all_deps if d.model_id == model_id]
        total = len(all_deps)
        start = (page - 1) * page_size
        return all_deps[start : start + page_size], total

    # ── API Keys ───────────────────────────────────────────────────────────

    def save_api_key(self, key: ApiKey) -> ApiKey:
        self._api_keys[key.id] = key
        return key

    def get_api_key(self, key_id: str) -> ApiKey | None:
        return self._api_keys.get(key_id)

    def list_api_keys(self, owner: str | None = None) -> list[ApiKey]:
        keys = list(self._api_keys.values())
        if owner:
            keys = [k for k in keys if k.owner == owner]
        return keys

    def revoke_api_key(self, key_id: str) -> bool:
        key = self._api_keys.get(key_id)
        if not key:
            return False
        key.is_active = False
        return True