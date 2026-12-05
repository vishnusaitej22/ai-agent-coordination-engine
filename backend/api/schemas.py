"""Pydantic schemas for the M7 workflow, agent, and memory APIs."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import AliasChoices, BaseModel, ConfigDict, Field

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

    model_config = ConfigDict(populate_by_name=True)

    task_id: str = Field(min_length=1)
    user_request: str = Field(
        min_length=1,
        validation_alias=AliasChoices("user_request", "query"),
    )
    context: dict[str, Any] = Field(
        default_factory=dict,
        validation_alias=AliasChoices("context", "constraints"),
    )
    session_id: Optional[str] = None
    workflow_type: str = "business_analysis"
    max_retries: int = Field(default=2, ge=0, le=5)


class WorkflowResponse(BaseModel):
    """Standard Contract E response containing workflow execution details."""

    workflow_id: str
    status: WorkflowStatus
    agents_executed: list[str] = Field(default_factory=list)
    final_result: Optional[dict[str, Any]] = None
    error: Optional[dict[str, Any]] = None
    approval_status: Optional[str] = None


class WorkflowDetailResponse(WorkflowResponse):
    """Extended workflow response exposing intermediate agent outputs for monitoring UI."""

    task_id: Optional[str] = None
    workflow_type: str = "business_analysis"
    user_request: Optional[str] = None
    context: dict[str, Any] = Field(default_factory=dict)
    current_agent: Optional[str] = None
    plan: Optional[dict[str, Any]] = None
    research_result: Optional[dict[str, Any]] = None
    analysis_result: Optional[dict[str, Any]] = None
    decision_result: Optional[dict[str, Any]] = None
    execution_result: Optional[dict[str, Any]] = None
    agent_outputs: dict[str, Any] = Field(default_factory=dict)
    retry_count: int = 0
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class WorkflowListResponse(BaseModel):
    """Paginated list of workflows for history and dashboard views."""

    total: int
    items: list[WorkflowDetailResponse]


class ApprovalRequest(BaseModel):
    """Human decision for a workflow waiting for approval."""

    decision: Literal["approved", "rejected"]
    comment: Optional[str] = None
    approver: str = "operator"


class AgentInfo(BaseModel):
    """Metadata describing a registered specialized agent."""

    name: str
    role: str
    description: str
    is_mock: bool = False
    status: str = "ready"
    last_executed_at: Optional[datetime] = None


class MemorySearchRequest(BaseModel):
    """Request payload for searching M6 long-term semantic memory."""

    query: str = Field(..., min_length=1)
    top_k: int = Field(default=5, ge=1, le=50)
    filters: Optional[dict[str, Any]] = None


class APIErrorResponse(BaseModel):
    """Consistent API error response."""

    code: str
    message: str
    details: Optional[dict[str, Any]] = None
