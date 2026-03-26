"""
tests/integration/test_deployments_api.py

Integration tests for the /api/v1/deployments endpoints.
"""

import pytest

from tests.conftest import ADMIN_HEADERS, MODEL_PAYLOAD, VIEWER_HEADERS

MODELS_BASE = "/api/v1/models"
BASE = "/api/v1/deployments"


# ── Helpers ───────────────────────────────────────────────────────────────────


@pytest.fixture
def registered_model(client):
    """Register a model and return its JSON response body."""
    return client.post(MODELS_BASE, json=MODEL_PAYLOAD, headers=ADMIN_HEADERS).json()


@pytest.fixture
def created_deployment(client, registered_model):
    """Create a deployment for the registered model and return its body."""
    payload = {
        "model_id": registered_model["id"],
        "region": "us-east-1",
        "replica_count": 2,
    }
    return client.post(BASE, json=payload, headers=ADMIN_HEADERS).json()


# ── Authentication ────────────────────────────────────────────────────────────


class TestAuthentication:
    def test_no_token_returns_401(self, client):
        assert client.get(BASE).status_code == 401

    def test_invalid_token_returns_401(self, client):
        resp = client.get(BASE, headers={"Authorization": "Bearer garbage"})
        assert resp.status_code == 401


# ── List deployments ──────────────────────────────────────────────────────────


class TestListDeployments:
    def test_empty_list(self, client):
        resp = client.get(BASE, headers=VIEWER_HEADERS)
        assert resp.status_code == 200
        assert resp.json()["items"] == []
        assert resp.json()["total"] == 0

    def test_viewer_can_list(self, client, created_deployment):
        resp = client.get(BASE, headers=VIEWER_HEADERS)
        assert resp.status_code == 200
        assert resp.json()["total"] == 1

    def test_filter_by_model_id(self, client, registered_model):
        # Create two deployments for same model
        payload = {"model_id": registered_model["id"], "region": "us-east-1", "replica_count": 1}
        client.post(BASE, json=payload, headers=ADMIN_HEADERS)
        client.post(BASE, json=payload, headers=ADMIN_HEADERS)

        resp = client.get(
            BASE,
            headers=VIEWER_HEADERS,
            params={"model_id": registered_model["id"]},
        )
        assert resp.json()["total"] == 2

    def test_filter_by_nonexistent_model_returns_empty(self, client):
        resp = client.get(BASE, headers=VIEWER_HEADERS, params={"model_id": "mdl_ghost"})
        assert resp.status_code == 200
        assert resp.json()["total"] == 0

    def test_pagination(self, client, registered_model):
        payload = {"model_id": registered_model["id"], "region": "us-east-1", "replica_count": 1}
        for _ in range(5):
            client.post(BASE, json=payload, headers=ADMIN_HEADERS)
        resp = client.get(BASE, headers=VIEWER_HEADERS, params={"page": 1, "page_size": 3})
        assert resp.json()["total"] == 5
        assert len(resp.json()["items"]) == 3


# ── Create deployment ─────────────────────────────────────────────────────────


class TestCreateDeployment:
    def test_admin_can_create(self, client, registered_model):
        payload = {
            "model_id": registered_model["id"],
            "region": "us-west-2",
            "replica_count": 3,
        }
        resp = client.post(BASE, json=payload, headers=ADMIN_HEADERS)
        assert resp.status_code == 201
        body = resp.json()
        assert body["id"].startswith("dep_")
        assert body["status"] == "pending"
        assert body["model_id"] == registered_model["id"]
        assert body["model_version"] == registered_model["version"]
        assert body["region"] == "us-west-2"
        assert body["replica_count"] == 3
        assert body["owner"] == "admin-user"

    def test_viewer_cannot_create(self, client, registered_model):
        payload = {
            "model_id": registered_model["id"],
            "region": "us-east-1",
            "replica_count": 1,
        }
        resp = client.post(BASE, json=payload, headers=VIEWER_HEADERS)
        assert resp.status_code == 403

    def test_unknown_model_returns_404(self, client):
        payload = {
            "model_id": "mdl_ghost",
            "region": "us-east-1",
            "replica_count": 1,
        }
        resp = client.post(BASE, json=payload, headers=ADMIN_HEADERS)
        assert resp.status_code == 404
        assert resp.json()["error"] == "MODEL_NOT_FOUND"

    def test_invalid_replica_count_returns_422(self, client, registered_model):
        payload = {
            "model_id": registered_model["id"],
            "region": "us-east-1",
            "replica_count": 0,
        }
        resp = client.post(BASE, json=payload, headers=ADMIN_HEADERS)
        assert resp.status_code == 422

    def test_missing_field_returns_422(self, client, registered_model):
        resp = client.post(
            BASE,
            json={"model_id": registered_model["id"]},
            headers=ADMIN_HEADERS,
        )
        assert resp.status_code == 422


# ── Get deployment ────────────────────────────────────────────────────────────


class TestGetDeployment:
    def test_get_existing_deployment(self, client, created_deployment):
        resp = client.get(f"{BASE}/{created_deployment['id']}", headers=VIEWER_HEADERS)
        assert resp.status_code == 200
        assert resp.json()["id"] == created_deployment["id"]

    def test_unknown_id_returns_404(self, client):
        resp = client.get(f"{BASE}/dep_ghost", headers=VIEWER_HEADERS)
        assert resp.status_code == 404
        assert resp.json()["error"] == "DEPLOYMENT_NOT_FOUND"

    def test_viewer_can_get(self, client, created_deployment):
        resp = client.get(f"{BASE}/{created_deployment['id']}", headers=VIEWER_HEADERS)
        assert resp.status_code == 200


# ── Update deployment status ──────────────────────────────────────────────────


class TestUpdateDeploymentStatus:
    def _patch(self, client, dep_id, status, message="", headers=ADMIN_HEADERS):
        return client.patch(
            f"{BASE}/{dep_id}/status",
            json={"status": status, "message": message},
            headers=headers,
        )

    def test_pending_to_provisioning(self, client, created_deployment):
        resp = self._patch(client, created_deployment["id"], "provisioning")
        assert resp.status_code == 200
        assert resp.json()["status"] == "provisioning"

    def test_full_lifecycle(self, client, created_deployment):
        dep_id = created_deployment["id"]
        self._patch(client, dep_id, "provisioning")
        resp = self._patch(client, dep_id, "running")
        assert resp.json()["status"] == "running"
        resp = self._patch(client, dep_id, "terminated")
        assert resp.json()["status"] == "terminated"

    def test_failure_path_with_message(self, client, created_deployment):
        resp = self._patch(
            client, created_deployment["id"], "failed", message="GPU OOM"
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "failed"
        assert resp.json()["status_message"] == "GPU OOM"

    def test_invalid_transition_returns_422(self, client, created_deployment):
        resp = self._patch(client, created_deployment["id"], "running")
        assert resp.status_code == 422
        assert resp.json()["error"] == "INVALID_STATE_TRANSITION"

    def test_viewer_cannot_update_status(self, client, created_deployment):
        resp = self._patch(
            client, created_deployment["id"], "provisioning", headers=VIEWER_HEADERS
        )
        assert resp.status_code == 403

    def test_nonexistent_deployment_returns_404(self, client):
        resp = self._patch(client, "dep_ghost", "provisioning")
        assert resp.status_code == 404

    def test_unknown_status_value_returns_422(self, client, created_deployment):
        resp = client.patch(
            f"{BASE}/{created_deployment['id']}/status",
            json={"status": "exploded"},
            headers=ADMIN_HEADERS,
        )
        assert resp.status_code == 422
