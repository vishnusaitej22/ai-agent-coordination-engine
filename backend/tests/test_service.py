
"""Integration tests for the LangGraph workflow service."""

import pytest
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from backend.api.schemas import ApprovalRequest, WorkflowRequest
from backend.api.service import (
    InvalidWorkflowStateError,
    WorkflowNotFoundError,
    WorkflowService,
)


def build_completed_workflow():
    """Build a small LangGraph workflow that completes successfully."""

    builder = StateGraph(dict)

    def complete_workflow(state):
        return {
            "status": "completed",
            "agents_executed": ["test_agent"],
            "final_result": {"answer": "Test completed successfully"},
        }

    builder.add_node("complete", complete_workflow)
    builder.add_edge(START, "complete")
    builder.add_edge("complete", END)

    return builder.compile(checkpointer=MemorySaver())


def build_approval_workflow():
    """Build a small LangGraph workflow that pauses for approval."""

    builder = StateGraph(dict)

    def mark_waiting(state):
        return {"status": "waiting_for_approval"}

    def wait_for_approval(state):
        decision = interrupt(
            {"message": "Waiting for human approval"}
        )

        return {
            "status": "completed",
            "approval_status": decision["decision"],
            "approval_comment": decision.get("comment"),
            "final_result": {
                "decision": decision["decision"]
            },
        }

    builder.add_node("mark_waiting", mark_waiting)
    builder.add_node("wait_for_approval", wait_for_approval)

    builder.add_edge(START, "mark_waiting")
    builder.add_edge("mark_waiting", "wait_for_approval")
    builder.add_edge("wait_for_approval", END)

    return builder.compile(checkpointer=MemorySaver())


def sample_request():
    return WorkflowRequest(
        task_id="task-test-001",
        user_request="Test the workflow service",
        context={"source": "unit_test"},
    )


def test_start_workflow():
    service = WorkflowService(workflow=build_completed_workflow())

    response = service.start_workflow(sample_request())

    assert response.workflow_id
    assert response.status == "completed"
    assert response.agents_executed == ["test_agent"]
    assert response.final_result == {
        "answer": "Test completed successfully"
    }


def test_get_workflow():
    service = WorkflowService(workflow=build_completed_workflow())

    created = service.start_workflow(sample_request())
    retrieved = service.get_workflow(created.workflow_id)

    assert retrieved.workflow_id == created.workflow_id
    assert retrieved.status == "completed"
    assert retrieved.final_result == created.final_result


def test_get_unknown_workflow():
    service = WorkflowService(workflow=build_completed_workflow())

    with pytest.raises(WorkflowNotFoundError):
        service.get_workflow("unknown-workflow-id")


def test_submit_approval_resumes_workflow():
    service = WorkflowService(workflow=build_approval_workflow())

    created = service.start_workflow(sample_request())

    assert created.status == "waiting_for_approval"

    response = service.submit_approval(
        created.workflow_id,
        ApprovalRequest(
            decision="approved",
            comment="Approved in test",
        ),
    )

    assert response.workflow_id == created.workflow_id
    assert response.status == "completed"
    assert response.approval_status == "approved"
    assert response.final_result == {"decision": "approved"}


def test_submit_approval_rejects_completed_workflow():
    service = WorkflowService(workflow=build_completed_workflow())

    created = service.start_workflow(sample_request())

    with pytest.raises(InvalidWorkflowStateError):
        service.submit_approval(
            created.workflow_id,
            ApprovalRequest(decision="approved"),
        )
