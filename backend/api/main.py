"""FastAPI application for the AI Agent Coordination & Decision Engine."""

from __future__ import annotations

import os
from typing import Any, Optional

from fastapi import Body, Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from backend.api.auth_routes import router as auth_router
from backend.api.auth_security import get_current_user

from backend.api.schemas import (
    AgentInfo,
    ApprovalRequest,
    MemorySearchRequest,
    WorkflowDetailResponse,
    WorkflowListResponse,
    WorkflowRequest,
    WorkflowResponse,
    WorkflowStatus,
)
from backend.api.service import (
    InvalidWorkflowStateError,
    WorkflowNotFoundError,
    WorkflowService,
)


def create_app(service: Optional[WorkflowService] = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    cors_origins_raw = os.getenv("CORS_ORIGINS", "http://localhost:5173")
    cors_origins = [origin.strip() for origin in cors_origins_raw.split(",") if origin.strip()]

    application = FastAPI(
        title="AI Agent Coordination Engine API",
        description="API for submitting, orchestrating, and monitoring coordinated AI agent workflows.",
        version="1.0.0",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(auth_router)

    return application


app = create_app()

# Compile the workflow once and reuse it for API requests.
workflow_service = WorkflowService()


@app.get("/health", tags=["health"])
@app.get("/api/v1/health", tags=["health"])
def health_check() -> dict[str, str]:
    """Check whether the API process is running."""
    return {
        "status": "healthy",
        "service": "AI Agent Coordination Engine API",
    }


@app.post(
    "/api/v1/workflows",
    response_model=WorkflowResponse,
    status_code=201,
    tags=["workflows"],
    dependencies=[Depends(get_current_user)],
)
def create_workflow(request: WorkflowRequest) -> WorkflowResponse:
    """Submit and execute a new workflow."""
    try:
        return workflow_service.start_workflow(request)
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail={
                "code": "WORKFLOW_EXECUTION_ERROR",
                "message": "The workflow could not be executed.",
            },
        ) from exc


@app.get(
    "/api/v1/workflows",
    response_model=WorkflowListResponse,
    tags=["workflows"],
    dependencies=[Depends(get_current_user)],
)
def list_workflows(
    status: Optional[WorkflowStatus] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> WorkflowListResponse:
    """List workflows with optional status filter and pagination."""
    return workflow_service.list_workflows(status=status, limit=limit, offset=offset)


@app.get(
    "/api/v1/workflows/{workflow_id}",
    response_model=WorkflowResponse,
    tags=["workflows"],
    dependencies=[Depends(get_current_user)],
)
def get_workflow(workflow_id: str) -> WorkflowResponse:
    """Get the latest status and result of a workflow."""
    try:
        return workflow_service.get_workflow(workflow_id)
    except WorkflowNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "WORKFLOW_NOT_FOUND",
                "message": str(exc),
            },
        ) from exc


@app.get(
    "/api/v1/workflows/{workflow_id}/detail",
    response_model=WorkflowDetailResponse,
    tags=["workflows"],
    dependencies=[Depends(get_current_user)],
)
def get_workflow_detail(workflow_id: str) -> WorkflowDetailResponse:
    """Get detailed workflow state including intermediate agent outputs."""
    try:
        return workflow_service.get_workflow_detail(workflow_id)
    except WorkflowNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "WORKFLOW_NOT_FOUND",
                "message": str(exc),
            },
        ) from exc


@app.get(
    "/api/v1/workflows/{workflow_id}/results",
    response_model=WorkflowResponse,
    tags=["workflows"],
    dependencies=[Depends(get_current_user)],
)
def get_workflow_results(workflow_id: str) -> WorkflowResponse:
    """Get the final workflow output."""
    return get_workflow(workflow_id)


@app.post(
    "/api/v1/workflows/{workflow_id}/approval",
    response_model=WorkflowResponse,
    tags=["workflows"],
    dependencies=[Depends(get_current_user)],
)
def submit_approval(
    workflow_id: str,
    approval: ApprovalRequest,
) -> WorkflowResponse:
    """Approve or reject a workflow waiting for human approval."""
    try:
        return workflow_service.submit_approval(workflow_id, approval)
    except WorkflowNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "WORKFLOW_NOT_FOUND",
                "message": str(exc),
            },
        ) from exc
    except InvalidWorkflowStateError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "INVALID_WORKFLOW_STATE",
                "message": str(exc),
            },
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail={
                "code": "APPROVAL_PROCESSING_ERROR",
                "message": "The approval decision could not be processed.",
            },
        ) from exc


@app.post(
    "/api/v1/workflows/{workflow_id}/approve",
    response_model=WorkflowResponse,
    tags=["workflows"],
    dependencies=[Depends(get_current_user)],
)
def approve_workflow_alias(
    workflow_id: str,
    payload: dict[str, Any] = Body(...),
) -> WorkflowResponse:
    """Alias for /approval supporting both {'decision': ...} and {'approved': bool}."""
    if "decision" in payload:
        approval = ApprovalRequest.model_validate(payload)
    elif "approved" in payload:
        approval = ApprovalRequest(
            decision="approved" if payload["approved"] else "rejected",
            comment=payload.get("comment"),
            approver=str(payload.get("approver") or "operator"),
        )
    else:
        raise HTTPException(
            status_code=422,
            detail="Request must include 'decision' or 'approved'.",
        )
    return submit_approval(workflow_id, approval)


@app.post(
    "/api/v1/workflows/{workflow_id}/cancel",
    response_model=WorkflowResponse,
    tags=["workflows"],
    dependencies=[Depends(get_current_user)],
)
def cancel_workflow(workflow_id: str) -> WorkflowResponse:
    """Cancel a pending or paused workflow."""
    try:
        return workflow_service.cancel_workflow(workflow_id)
    except WorkflowNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail={"code": "WORKFLOW_NOT_FOUND", "message": str(exc)},
        ) from exc
    except InvalidWorkflowStateError as exc:
        raise HTTPException(
            status_code=409,
            detail={"code": "INVALID_WORKFLOW_STATE", "message": str(exc)},
        ) from exc


@app.get(
    "/api/v1/agents",
    response_model=list[AgentInfo],
    tags=["agents"],
    dependencies=[Depends(get_current_user)],
)
def list_agents() -> list[AgentInfo]:
    """List all registered specialized agents and their status."""
    return workflow_service.get_agent_catalog()


@app.get(
    "/api/v1/agents/{agent_name}/status",
    tags=["agents"],
    dependencies=[Depends(get_current_user)],
)
def get_agent_status(agent_name: str) -> dict[str, Any]:
    """Return recent execution history and status for a specific agent."""
    try:
        return workflow_service.get_agent_status(agent_name)
    except WorkflowNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail={"code": "AGENT_NOT_FOUND", "message": str(exc)},
        ) from exc


@app.get(
    "/api/v1/memory/short-term/{session_id}",
    tags=["memory"],
    dependencies=[Depends(get_current_user)],
)
def get_short_term_memory(
    session_id: str,
    limit: int = Query(default=10, ge=1, le=100),
) -> dict[str, Any]:
    """Retrieve short-term conversation history for a session via M6."""
    return workflow_service.get_short_term_memory(session_id, limit=limit)


@app.get(
    "/api/v1/memory/shared/{workflow_id}",
    tags=["memory"],
    dependencies=[Depends(get_current_user)],
)
def get_shared_workflow_memory(workflow_id: str) -> dict[str, Any]:
    """Retrieve shared inter-agent context stored for a workflow via M6."""
    return workflow_service.get_shared_memory(workflow_id)


@app.post(
    "/api/v1/memory/long-term/search",
    tags=["memory"],
    dependencies=[Depends(get_current_user)],
)
def search_long_term_memory(payload: MemorySearchRequest) -> dict[str, Any]:
    """Search persistent long-term semantic memory via M6."""
    return workflow_service.search_long_term_memory(
        query=payload.query,
        top_k=payload.top_k,
        filters=payload.filters,
    )
