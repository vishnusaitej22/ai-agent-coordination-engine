"""Pydantic schemas for the workflow API."""

from typing import Any, Literal

from pydantic import BaseModel, Field


WorkflowStatus = Literal[
    "pending",
    "running",
    "completed",
    "failed",
    "skipped",
    "waiting_for_approval",
]


class WorkflowRequest(BaseModel):
    """Request to start a new agent workflow."""

    task_id: str = Field(min_length=1)
    user_request: str = Field(min_length=1)
    context: dict[str, Any] = Field(default_factory=dict)
    session_id: str | None = None
    max_retries: int = Field(default=2, ge=0, le=5)


class WorkflowResponse(BaseModel):
    """Standard response containing workflow execution details."""

    workflow_id: str
    status: WorkflowStatus
    agents_executed: list[str] = Field(default_factory=list)
    final_result: dict[str, Any] | None = None
    error: dict[str, Any] | None = None
    approval_status: str | None = None


class ApprovalRequest(BaseModel):
    """Human decision for a workflow waiting for approval."""

    decision: Literal["approved", "rejected"]
    comment: str | None = None


class APIErrorResponse(BaseModel):
    """Consistent API error response."""

    code: str
    message: str
    details: dict[str, Any] | None = None
