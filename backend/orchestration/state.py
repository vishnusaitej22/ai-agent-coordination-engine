"""Shared LangGraph workflow state definition (TypedDict)."""

from __future__ import annotations

from typing import Any, Optional, TypedDict


class WorkflowState(TypedDict):
    """Shared state passed across all nodes in the LangGraph orchestrator."""

    workflow_id: str
    task_id: str
    session_id: Optional[str]
    user_request: str
    context: dict[str, Any]

    plan: Optional[dict[str, Any]]
    research_result: Optional[dict[str, Any]]
    analysis_result: Optional[dict[str, Any]]
    decision_result: Optional[dict[str, Any]]
    execution_result: Optional[dict[str, Any]]

    agent_outputs: dict[str, Any]
    agents_executed: list[str]
    current_agent: Optional[str]
    next_agent: Optional[str]

    status: str
    final_result: Optional[dict[str, Any]]
    error: Optional[dict[str, Any]]

    retry_count: int
    retry_attempts: dict[str, int]
    max_retries: int

    requires_approval: bool
    approval_status: str
    approval_comment: Optional[str]


def create_initial_state(
    workflow_id: str,
    task_id: str,
    user_request: str,
    context: Optional[dict[str, Any]] = None,
    session_id: Optional[str] = None,
    max_retries: int = 2,
