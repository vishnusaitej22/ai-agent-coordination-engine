"""End-to-end M7 integration tests covering orchestration, M3/M5/M6 wiring, DB, and extended APIs."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.api import main as api_main
from backend.api.service import WorkflowService
from backend.database.connection import configure_engine, init_db
from backend.orchestration.graph import build_workflow
from backend.orchestration.nodes import WorkflowNodeDependencies, _FallbackMemoryManager
from backend.orchestration.state import create_initial_state
from backend.workflows.business_workflow import BusinessWorkflowRunner
from backend.workflows.workflow_manager import WorkflowManager


def _build_isolated_service(tmp_path: Path) -> WorkflowService:
    db_url = f"sqlite:///{tmp_path / 'test_m7.db'}"
    configure_engine(db_url)
    init_db()
    deps = WorkflowNodeDependencies(memory_manager=_FallbackMemoryManager())
    manager = WorkflowManager(persist_to_db=True)
    return WorkflowService(deps=deps, manager=manager)


def test_end_to_end_workflow_with_real_m5_and_memory(tmp_path: Path) -> None:
    deps = WorkflowNodeDependencies(memory_manager=_FallbackMemoryManager())
    workflow = build_workflow(deps=deps)

    state = create_initial_state(
        workflow_id="wf-e2e-001",
        task_id="TASK-E2E-001",
        user_request="Analyze sales performance and recommend improvements",
        session_id="sess-e2e-1",
    )
    config = {"configurable": {"thread_id": "wf-e2e-001"}}
    result = workflow.invoke(state, config=config)

    assert result["status"] == "completed"
    assert result["agents_executed"] == [
        "planning_agent",
        "research_agent",
        "analysis_agent",
        "decision_agent",
        "response_agent",
    ]
    assert result["plan"] is not None
    assert result["research_result"] is not None
    assert result["analysis_result"] is not None
    assert result["decision_result"] is not None
    assert result["final_result"] is not None
    assert "decision_agent" in result["agent_outputs"]

    # Verify M6 memory hooks populated short-term, shared, and long-term stores.
    assert len(deps.memory_manager.get_short_term("sess-e2e-1")) == 2
    assert "analysis_agent" in deps.memory_manager.get_shared_context("wf-e2e-001")
    assert len(deps.memory_manager.retrieve_long_term("sales performance")) == 1


def test_business_workflow_runner_with_m3_execution_tool(tmp_path: Path) -> None:
    deps = WorkflowNodeDependencies(memory_manager=_FallbackMemoryManager())
    runner = BusinessWorkflowRunner(deps=deps)

    paused = runner.run(
        workflow_id="wf-tool-001",
        task_id="TASK-TOOL-001",
        user_request="Calculate total sales and apply decision",
        context={
            "requires_approval": True,
            "execution_tool": {
                "tool": "calculate_total",
                "parameters": {"values": [50000, 15000, 8000]},
            },
        },
    )
    assert paused["status"] == "waiting_for_approval"

    completed = runner.resume_approval(
        workflow_id="wf-tool-001",
        decision="approved",
        comment="Confirmed by operator",
    )
    assert completed["status"] == "completed"
    assert completed["approval_status"] == "approved"
    assert completed["execution_result"]["tool"] == "calculate_total"
    assert completed["execution_result"]["result"] == 73000.0
    assert "execution_tool" in completed["agents_executed"]


def test_extended_api_endpoints_and_db_persistence(tmp_path: Path, monkeypatch) -> None:
    service = _build_isolated_service(tmp_path)
    monkeypatch.setattr(api_main, "workflow_service", service)
    client = TestClient(api_main.app)

    health = client.get("/api/v1/health")
    assert health.status_code == 200

    agents = client.get("/api/v1/agents")
    assert agents.status_code == 200
    assert len(agents.json()) == 5

    created = client.post(
        "/api/v1/workflows",
        json={
            "task_id": "TASK-DB-001",
            "user_request": "Evaluate cloud hosting options",
            "session_id": "sess-api-1",
            "context": {
                "requires_approval": True,
                "execution_tool": {
                    "tool": "calculate_total",
                    "parameters": {"values": [50000, 15000, 8000]},
                },
            },
        },
    )
    assert created.status_code == 201
    wf_id = created.json()["workflow_id"]
    assert created.json()["status"] == "waiting_for_approval"

    # Approve via /approve alias using boolean payload.
    approved = client.post(
        f"/api/v1/workflows/{wf_id}/approve",
        json={"approved": True, "comment": "Looks good"},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "completed"

    detail = client.get(f"/api/v1/workflows/{wf_id}/detail")
    assert detail.status_code == 200
    assert detail.json()["task_id"] == "TASK-DB-001"
    assert detail.json()["analysis_result"] is not None
    assert detail.json()["execution_result"] is not None
    assert detail.json()["execution_result"]["result"] == 73000.0

    listed = client.get("/api/v1/workflows?status=completed")
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    agent_status = client.get("/api/v1/agents/analysis_agent/status")
    assert agent_status.status_code == 200
    assert agent_status.json()["total_recent"] == 1

    short_term = client.get("/api/v1/memory/short-term/sess-api-1")
    assert short_term.status_code == 200
    assert len(short_term.json()["items"]) == 2


def test_save_memory_extracts_m2_final_response_and_cancel_endpoint(tmp_path: Path, monkeypatch) -> None:
    from langgraph.checkpoint.memory import MemorySaver
    from backend.orchestration.graph import get_checkpointer
    from backend.orchestration.nodes import WorkflowNodes

    assert isinstance(get_checkpointer(), MemorySaver)

    memory = _FallbackMemoryManager()
    nodes = WorkflowNodes(deps=WorkflowNodeDependencies(memory_manager=memory))
    nodes.save_memory(
        {
            "workflow_id": "wf-m2-mem",
            "task_id": "TASK-M2",
            "session_id": "sess-m2",
            "user_request": "Summarize Q4 sales",
            "status": "completed",
            "final_result": {"final_response": "Q4 revenue grew by 12%."},
            "agents_executed": ["response_agent"],
        }
    )
    items = memory.get_short_term("sess-m2")
    assert items[0]["content"] == "Q4 revenue grew by 12%."

    service = _build_isolated_service(tmp_path)
    monkeypatch.setattr(api_main, "workflow_service", service)
    client = TestClient(api_main.app)

    waiting = client.post(
        "/api/v1/workflows",
        json={
            "task_id": "TASK-CANCEL-1",
            "user_request": "Evaluate deployment action",
            "context": {"requires_approval": True},
        },
    )
    assert waiting.status_code == 201
    wf_id = waiting.json()["workflow_id"]

    cancelled = client.post(f"/api/v1/workflows/{wf_id}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "skipped"
