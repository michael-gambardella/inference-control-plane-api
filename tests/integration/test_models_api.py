"""
tests/integration/test_models_api.py

Integration tests for the /api/v1/models endpoints.
Covers authentication, authorization, happy paths, and error cases.
"""

import pytest

from tests.conftest import ADMIN_HEADERS, MODEL_PAYLOAD, VIEWER_HEADERS

BASE = "/api/v1/models"


# ── Authentication ────────────────────────────────────────────────────────────


class TestAuthentication:
    def test_no_token_returns_401(self, client):
        assert client.get(BASE).status_code == 401

    def test_invalid_token_returns_401(self, client):
        resp = client.get(BASE, headers={"Authorization": "Bearer bad.token.here"})
        assert resp.status_code == 401

    def test_malformed_header_returns_401(self, client):
        resp = client.get(BASE, headers={"Authorization": "NotBearer abc"})
        assert resp.status_code == 401


# ── List models ───────────────────────────────────────────────────────────────


class TestListModels:
    def test_empty_list(self, client):
        resp = client.get(BASE, headers=VIEWER_HEADERS)
        assert resp.status_code == 200
        body = resp.json()
        assert body["items"] == []
        assert body["total"] == 0
        assert body["page"] == 1

    def test_viewer_can_list(self, client):
        client.post(BASE, json=MODEL_PAYLOAD, headers=ADMIN_HEADERS)
        resp = client.get(BASE, headers=VIEWER_HEADERS)
        assert resp.status_code == 200
        assert resp.json()["total"] == 1

    def test_pagination_params(self, client):
        for i in range(5):
            payload = {**MODEL_PAYLOAD, "version": f"1.{i}.0"}
            client.post(BASE, json=payload, headers=ADMIN_HEADERS)
        resp = client.get(BASE, headers=VIEWER_HEADERS, params={"page": 2, "page_size": 3})
        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 5
        assert len(body["items"]) == 2

    def test_status_filter(self, client):
        resp1 = client.post(BASE, json=MODEL_PAYLOAD, headers=ADMIN_HEADERS)
        model_id = resp1.json()["id"]
        # Deprecate the model
        client.patch(
            f"{BASE}/{model_id}",
            json={"status": "deprecated"},
            headers=ADMIN_HEADERS,
        )
        active_resp = client.get(BASE, headers=VIEWER_HEADERS, params={"status": "active"})
        assert active_resp.json()["total"] == 0
        deprecated_resp = client.get(
            BASE, headers=VIEWER_HEADERS, params={"status": "deprecated"}
        )
        assert deprecated_resp.json()["total"] == 1


# ── Register model ────────────────────────────────────────────────────────────


class TestRegisterModel:
    def test_admin_can_register(self, client):
        resp = client.post(BASE, json=MODEL_PAYLOAD, headers=ADMIN_HEADERS)
        assert resp.status_code == 201
        body = resp.json()
        assert body["id"].startswith("mdl_")
        assert body["name"] == MODEL_PAYLOAD["name"]
        assert body["status"] == "active"
        assert body["owner"] == "admin-user"

    def test_viewer_cannot_register(self, client):
        resp = client.post(BASE, json=MODEL_PAYLOAD, headers=VIEWER_HEADERS)
        assert resp.status_code == 403

    def test_duplicate_name_version_returns_409(self, client):
        client.post(BASE, json=MODEL_PAYLOAD, headers=ADMIN_HEADERS)
        resp = client.post(BASE, json=MODEL_PAYLOAD, headers=ADMIN_HEADERS)
        assert resp.status_code == 409
        assert resp.json()["error"] == "MODEL_ALREADY_EXISTS"

    def test_invalid_name_returns_422(self, client):
        payload = {**MODEL_PAYLOAD, "name": "UPPERCASE_INVALID"}
        resp = client.post(BASE, json=payload, headers=ADMIN_HEADERS)
        assert resp.status_code == 422

    def test_missing_required_field_returns_422(self, client):
        payload = {k: v for k, v in MODEL_PAYLOAD.items() if k != "artifact_uri"}
        resp = client.post(BASE, json=payload, headers=ADMIN_HEADERS)
        assert resp.status_code == 422

    def test_invalid_framework_returns_422(self, client):
        payload = {**MODEL_PAYLOAD, "framework": "tensorflow-js-turbo"}
        resp = client.post(BASE, json=payload, headers=ADMIN_HEADERS)
        assert resp.status_code == 422

    def test_response_includes_resource_config(self, client):
        resp = client.post(BASE, json=MODEL_PAYLOAD, headers=ADMIN_HEADERS)
        cfg = resp.json()["resource_config"]
        assert cfg["gpu_memory_gb"] == 16.0
        assert cfg["cpu_cores"] == 4


# ── Get model ─────────────────────────────────────────────────────────────────


class TestGetModel:
    def test_get_registered_model(self, client):
        created = client.post(BASE, json=MODEL_PAYLOAD, headers=ADMIN_HEADERS).json()
        resp = client.get(f"{BASE}/{created['id']}", headers=VIEWER_HEADERS)
        assert resp.status_code == 200
        assert resp.json()["id"] == created["id"]

    def test_unknown_id_returns_404(self, client):
        resp = client.get(f"{BASE}/mdl_ghost", headers=VIEWER_HEADERS)
        assert resp.status_code == 404
        assert resp.json()["error"] == "MODEL_NOT_FOUND"

    def test_viewer_can_get(self, client):
        created = client.post(BASE, json=MODEL_PAYLOAD, headers=ADMIN_HEADERS).json()
        resp = client.get(f"{BASE}/{created['id']}", headers=VIEWER_HEADERS)
        assert resp.status_code == 200


# ── Update model ──────────────────────────────────────────────────────────────


class TestUpdateModel:
    def test_admin_can_update_description(self, client):
        created = client.post(BASE, json=MODEL_PAYLOAD, headers=ADMIN_HEADERS).json()
        resp = client.patch(
            f"{BASE}/{created['id']}",
            json={"description": "updated"},
            headers=ADMIN_HEADERS,
        )
        assert resp.status_code == 200
        assert resp.json()["description"] == "updated"

    def test_viewer_cannot_update(self, client):
        created = client.post(BASE, json=MODEL_PAYLOAD, headers=ADMIN_HEADERS).json()
        resp = client.patch(
            f"{BASE}/{created['id']}",
            json={"description": "x"},
            headers=VIEWER_HEADERS,
        )
        assert resp.status_code == 403

    def test_valid_status_transition(self, client):
        created = client.post(BASE, json=MODEL_PAYLOAD, headers=ADMIN_HEADERS).json()
        resp = client.patch(
            f"{BASE}/{created['id']}",
            json={"status": "deprecated"},
            headers=ADMIN_HEADERS,
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "deprecated"

    def test_invalid_status_transition_returns_422(self, client):
        created = client.post(BASE, json=MODEL_PAYLOAD, headers=ADMIN_HEADERS).json()
        resp = client.patch(
            f"{BASE}/{created['id']}",
            json={"status": "archived"},
            headers=ADMIN_HEADERS,
        )
        assert resp.status_code == 422

    def test_update_nonexistent_returns_404(self, client):
        resp = client.patch(
            f"{BASE}/mdl_ghost",
            json={"description": "x"},
            headers=ADMIN_HEADERS,
        )
        assert resp.status_code == 404

    def test_update_tags(self, client):
        created = client.post(BASE, json=MODEL_PAYLOAD, headers=ADMIN_HEADERS).json()
        resp = client.patch(
            f"{BASE}/{created['id']}",
            json={"tags": {"stage": "prod"}},
            headers=ADMIN_HEADERS,
        )
        assert resp.status_code == 200
        assert resp.json()["tags"] == {"stage": "prod"}


# ── Delete model ──────────────────────────────────────────────────────────────


class TestDeleteModel:
    def test_admin_can_delete(self, client):
        created = client.post(BASE, json=MODEL_PAYLOAD, headers=ADMIN_HEADERS).json()
        resp = client.delete(f"{BASE}/{created['id']}", headers=ADMIN_HEADERS)
        assert resp.status_code == 204
        assert resp.content == b""

    def test_deleted_model_is_gone(self, client):
        created = client.post(BASE, json=MODEL_PAYLOAD, headers=ADMIN_HEADERS).json()
        client.delete(f"{BASE}/{created['id']}", headers=ADMIN_HEADERS)
        resp = client.get(f"{BASE}/{created['id']}", headers=VIEWER_HEADERS)
        assert resp.status_code == 404

    def test_viewer_cannot_delete(self, client):
        created = client.post(BASE, json=MODEL_PAYLOAD, headers=ADMIN_HEADERS).json()
        resp = client.delete(f"{BASE}/{created['id']}", headers=VIEWER_HEADERS)
        assert resp.status_code == 403

    def test_delete_nonexistent_returns_404(self, client):
        resp = client.delete(f"{BASE}/mdl_ghost", headers=ADMIN_HEADERS)
        assert resp.status_code == 404
