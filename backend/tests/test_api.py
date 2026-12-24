"""Tests for the FastAPI workflow endpoints."""
import pytest
from types import SimpleNamespace
from backend.api.auth_security import get_current_user
from fastapi.testclient import TestClient

from backend.api.main import app, workflow_service
from backend.api.service import (
    InvalidWorkflowStateError,
    WorkflowNotFoundError,
)


client = TestClient(app)

@pytest.fixture(autouse=True)
def authenticated_test_user():
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id="test-user",
        is_active=True,
    )
    yield
    app.dependency_overrides.pop(get_current_user, None)


def sample_workflow_response():
    return {
        "workflow_id": "test-workflow-123",
        "status": "completed",
        "agents_executed": ["planning_agent", "research_agent"],
        "final_result": {"answer": "Test result"},
        "error": None,
        "approval_status": "not_required",
    }


def test_health_endpoint():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_create_workflow(monkeypatch):
    monkeypatch.setattr(
        workflow_service,
        "start_workflow",
        lambda request: sample_workflow_response(),
    )

    response = client.post(
        "/api/v1/workflows",
        json={
            "task_id": "task-123",
            "user_request": "Analyze the sales data",
            "context": {},
        },
    )

    assert response.status_code == 201
    assert response.json()["workflow_id"] == "test-workflow-123"
    assert response.json()["status"] == "completed"


def test_get_workflow(monkeypatch):
    monkeypatch.setattr(
        workflow_service,
        "get_workflow",
        lambda workflow_id: sample_workflow_response(),
    )

    response = client.get("/api/v1/workflows/test-workflow-123")

    assert response.status_code == 200
    assert response.json()["workflow_id"] == "test-workflow-123"


def test_get_unknown_workflow(monkeypatch):
    def raise_not_found(workflow_id):
        raise WorkflowNotFoundError("Workflow not found.")

    monkeypatch.setattr(
        workflow_service,
        "get_workflow",
        raise_not_found,
    )

    response = client.get("/api/v1/workflows/unknown-workflow")

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "WORKFLOW_NOT_FOUND"


def test_submit_approval(monkeypatch):
    approved_response = sample_workflow_response()
    approved_response["approval_status"] = "approved"

    monkeypatch.setattr(
        workflow_service,
        "submit_approval",
        lambda workflow_id, approval: approved_response,
    )

    response = client.post(
        "/api/v1/workflows/test-workflow-123/approval",
        json={
            "decision": "approved",
            "comment": "Approved for execution",
        },
    )

    assert response.status_code == 200
    assert response.json()["approval_status"] == "approved"


def test_approval_when_workflow_not_waiting(monkeypatch):
    def raise_invalid_state(workflow_id, approval):
        raise InvalidWorkflowStateError(
            "This workflow is not waiting for approval."
        )

    monkeypatch.setattr(
        workflow_service,
        "submit_approval",
        raise_invalid_state,
    )

    response = client.post(
        "/api/v1/workflows/test-workflow-123/approval",
        json={"decision": "approved"},
    )

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "INVALID_WORKFLOW_STATE"


def test_invalid_approval_decision():
    response = client.post(
        "/api/v1/workflows/test-workflow-123/approval",
        json={"decision": "maybe"},
    )

    assert response.status_code == 422


def test_invalid_workflow_request():
    response = client.post(
        "/api/v1/workflows",
        json={
            "task_id": "",
            "user_request": "",
        },
    )

    assert response.status_code == 422
