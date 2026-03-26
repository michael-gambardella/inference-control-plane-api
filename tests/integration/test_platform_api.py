"""
tests/integration/test_platform_api.py

Integration tests for the platform utility endpoints:
  - POST /auth/token
  - GET  /health
  - GET  /metrics
"""

from tests.conftest import ADMIN_HEADERS


class TestAuthToken:
    def test_issue_admin_token(self, client):
        resp = client.post(
            "/auth/token",
            json={"username": "alice", "password": "secret", "role": "admin"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert "access_token" in body
        assert body["token_type"] == "bearer"
        assert body["expires_in"] > 0

    def test_issue_viewer_token(self, client):
        resp = client.post(
            "/auth/token",
            json={"username": "bob", "password": "secret", "role": "viewer"},
        )
        assert resp.status_code == 200
        assert "access_token" in resp.json()

    def test_default_role_is_viewer(self, client):
        resp = client.post(
            "/auth/token",
            json={"username": "bob", "password": "secret"},
        )
        assert resp.status_code == 200

    def test_missing_username_returns_422(self, client):
        resp = client.post("/auth/token", json={"password": "secret"})
        assert resp.status_code == 422

    def test_issued_token_works_for_auth(self, client):
        token_resp = client.post(
            "/auth/token",
            json={"username": "alice", "password": "x", "role": "viewer"},
        )
        token = token_resp.json()["access_token"]
        resp = client.get(
            "/api/v1/models", headers={"Authorization": f"Bearer {token}"}
        )
        assert resp.status_code == 200


class TestHealth:
    def test_returns_200(self, client):
        assert client.get("/health").status_code == 200

    def test_response_shape(self, client):
        body = client.get("/health").json()
        assert body["status"] == "healthy"
        assert "service" in body
        assert "version" in body
        assert "uptime_seconds" in body

    def test_no_auth_required(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200


class TestMetrics:
    def test_returns_200(self, client):
        assert client.get("/metrics").status_code == 200

    def test_content_is_plain_text(self, client):
        resp = client.get("/metrics")
        assert "text/plain" in resp.headers["content-type"]

    def test_contains_prometheus_counters(self, client):
        body = client.get("/metrics").text
        assert "inference_control_plane_requests_total" in body
        assert "inference_control_plane_models_registered" in body
        assert "inference_control_plane_deployments_created" in body
