"""FastAPI application for the AI Agent Coordination Engine."""

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse

from backend.api.schemas import (
    ApprovalRequest,
    WorkflowRequest,
    WorkflowResponse,
)
from backend.api.service import (
    InvalidWorkflowStateError,
    WorkflowNotFoundError,
    WorkflowService,
)


app = FastAPI(
    title="AI Agent Coordination Engine API",
    description="API for submitting and managing coordinated AI agent workflows.",
    version="1.0.0",
)

# Compile the workflow once and reuse it for API requests.
workflow_service = WorkflowService()


@app.get("/health")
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
    "/api/v1/workflows/{workflow_id}",
    response_model=WorkflowResponse,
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


@app.post(
    "/api/v1/workflows/{workflow_id}/approval",
    response_model=WorkflowResponse,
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
