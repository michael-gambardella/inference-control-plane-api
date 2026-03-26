# Inference Control Plane API

A production-style REST API that models the core concerns of an AI inference platform — model registry management, deployment lifecycle orchestration, security, and observability. Built as a portfolio project targeting a Software Engineer role at a cloud/AI infrastructure company.

---

## What It Demonstrates

| Concern | Implementation |
|---|---|
| API design & resource management | Full model registry with typed Pydantic v2 schemas, paginated list endpoints, resource config management |
| Platform workflows | Deployment lifecycle with an enforced state machine (`PENDING → PROVISIONING → RUNNING → TERMINATED`) |
| Security & authentication | JWT Bearer tokens (HS256) + RBAC (`admin` / `viewer` roles) via composable FastAPI dependencies |
| Customer-facing configuration | `/models` and `/deployments` endpoints with full CRUD and validated request/response schemas |
| Observability | `/health` liveness check, `/metrics` Prometheus-format counters, structured JSON request logging with correlation IDs |
| Testing | 107-test suite: unit tests for domain logic and services, integration tests for every HTTP endpoint |

---

## Tech Stack

- **Python 3.13** / **FastAPI 0.115** / **Uvicorn**
- **Pydantic v2** — request/response validation, settings management
- **python-jose** — JWT encoding/decoding
- **pytest** + **httpx** — test suite
- In-memory repository (no database dependency for local dev)

---

## Project Structure

```
inference-platform-control/
├── app/
│   ├── api/v1/
│   │   ├── deps.py              # FastAPI dependency providers (service injection)
│   │   └── endpoints/
│   │       ├── deployments.py   # /deployments route handlers
│   │       ├── models.py        # /models route handlers
│   │       └── platform.py      # /auth/token, /health, /metrics
│   ├── core/
│   │   ├── config.py            # Environment-driven settings (pydantic-settings)
│   │   ├── exceptions.py        # Typed exception hierarchy → HTTP status codes
│   │   └── security.py          # JWT creation/validation, RBAC dependencies
│   ├── db/
│   │   └── repository.py        # InMemoryRepository (swap for Postgres with no service changes)
│   ├── models/
│   │   └── domain.py            # Pure Python domain objects + state machines
│   ├── schemas/
│   │   ├── auth.py              # TokenRequest, TokenResponse, TokenPayload
│   │   ├── deployments.py       # DeploymentCreate, DeploymentOut, etc.
│   │   └── models.py            # ModelCreate, ModelOut, ResourceConfigSchema, etc.
│   └── main.py                  # App factory, middleware, exception handlers, DI wiring
└── tests/
    ├── conftest.py              # Shared fixtures (TestClient, auth headers)
    ├── integration/
    │   ├── test_deployments_api.py
    │   ├── test_models_api.py
    │   └── test_platform_api.py
    └── unit/
        ├── test_deployment_service.py
        ├── test_domain.py
        └── test_model_service.py
```

---

## Setup

```bash
# 1. Clone and enter the project
git clone <repo-url>
cd inference-platform-control

# 2. Create and activate a virtual environment
python -m venv venv
# Windows
venv\Scripts\activate
# macOS / Linux
source venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt
```

---

## Running the Server

```bash
uvicorn app.main:app --reload --port 8000
```

The interactive API docs (Swagger UI) are available at **http://127.0.0.1:8000/docs**.

---

## Authentication

All `/api/v1/*` endpoints require a JWT Bearer token. To get one:

```bash
curl -X POST http://127.0.0.1:8000/auth/token \
  -H "Content-Type: application/json" \
  -d '{"username": "you", "password": "any", "role": "admin"}'
```

Use `"role": "viewer"` for read-only access. Copy the returned `access_token` and click **Authorize** in the Swagger UI, or pass it as:

```
Authorization: Bearer <token>
```

> In production this endpoint would validate credentials against a user store or OAuth provider. Here any non-empty credentials are accepted so the API is self-contained and explorable without a database.

---

## API Endpoints

### Platform

| Method | Path | Auth | Description |
|---|---|---|---|
| `POST` | `/auth/token` | None | Issue a JWT access token |
| `GET` | `/health` | None | Liveness + readiness check |
| `GET` | `/metrics` | None | Prometheus-format counters |

### Models

| Method | Path | Role | Description |
|---|---|---|---|
| `GET` | `/api/v1/models` | viewer | List models (paginated, filterable by status) |
| `POST` | `/api/v1/models` | admin | Register a new model |
| `GET` | `/api/v1/models/{id}` | viewer | Get a model by ID |
| `PATCH` | `/api/v1/models/{id}` | admin | Update description, tags, resource config, or status |
| `DELETE` | `/api/v1/models/{id}` | admin | Remove a model from the registry |

**Model status transitions:** `active → deprecated → archived` (enforced — no skipping, no reverting)

### Deployments

| Method | Path | Role | Description |
|---|---|---|---|
| `GET` | `/api/v1/deployments` | viewer | List deployments (filterable by model ID, paginated) |
| `POST` | `/api/v1/deployments` | admin | Create a deployment for a registered model |
| `GET` | `/api/v1/deployments/{id}` | viewer | Get a deployment by ID |
| `PATCH` | `/api/v1/deployments/{id}/status` | admin | Advance deployment through the state machine |

**Deployment state machine:**
```
PENDING → PROVISIONING → RUNNING → TERMINATED
    └──────────────────→ FAILED (terminal)
```

---

## Running Tests

```bash
pytest
```

To run with verbose output:

```bash
pytest -v
```

To run only unit or integration tests:

```bash
pytest tests/unit/
pytest tests/integration/
```

The test suite uses an isolated in-memory repository per test — no server process or external dependencies required.

---

## Architecture Notes

**Layered design:** Route handlers → Service layer → Repository → Domain objects. Each layer has a single responsibility; business logic never lives in route handlers.

**Dependency injection:** Services are injected via FastAPI's `Depends()`. `main.py` wires a shared repository-backed instance for production; tests override the same DI functions with fresh in-memory instances — no monkeypatching.

**Domain-driven state machines:** Status transition rules live on the domain objects (`Model.transition_status`, `Deployment.transition_status`), not in services or routes. This keeps the rules co-located with the data they protect.

**Error handling:** A typed exception hierarchy (`ControlPlaneError` → `ModelNotFoundError`, etc.) maps directly to HTTP status codes. A single global handler in `main.py` converts any domain error to a consistent JSON envelope `{"error": "...", "detail": "..."}`.
