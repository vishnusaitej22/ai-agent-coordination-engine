       """FastAPI endpoint tests for M7 REST API contracts."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.database.connection import Base, get_db
from backend.main import create_app
from backend.workflows.workflow_manager import WorkflowManager


def _create_test_client(tmp_path: Path) -> TestClient:
    db_path = tmp_path / "test_api.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(
        autocommit=False, autoflush=False, bind=engine, expire_on_commit=False
    )

    app = create_app(workflow_manager=WorkflowManager())

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app)


def test_health_and_agent_endpoints(tmp_path: Path) -> None:
    with _create_test_client(tmp_path) as client:
        res = client.get("/api/v1/health")
        assert res.status_code == 200
        assert res.json()["status"] == "ok" assert mem_res.status_code == 200
        assert len(mem_res.json()["items"]) == 2

        search_res = client.post(
            "/api/v1/memory/long-term/search",
            json={"query": "cloud hosting providers", "top_k": 3},
        )
        assert search_res.status_code == 200
        assert len(search_res.json()["matches"]) >= 1


def test_approval_workflow_api_flow_and_errors(tmp_path: Path) -> None:
    with _create_test_client(tmp_path) as client:
        res = client.post(
            "/api/v1/workflows",
            json={
                "task_id": "TASK-API-APP",
                "user_request": "Provision recommended cluster",
                "context": {"require_approval": True},
                "auto_run": True,
            },
        )
        assert res.status_code == 201
        wf_id = res.json()["workflow_id"]
        assert res.json()["status"] == "waiting_for_approval"

        approve_res = client.post(
            f"/api/v1/workflows/{wf_id}/approve",
            json={"approved": True, "approver": "admin", "comment": "Proceed"},
        )
        assert approve_res.status_code == 200
        assert approve_res.json()["status"] == "completed"
        assert approve_res.json()["approval_status"] == "approved"

        missing_res = client.get("/api/v1/workflows/nonexistent-id")
        assert missing_res.status_code == 404
