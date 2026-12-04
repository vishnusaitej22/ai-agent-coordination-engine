"""Service layer connecting the API to the LangGraph workflow."""

from typing import Any
from uuid import uuid4

from langgraph.types import Command

from backend.api.schemas import (
    ApprovalRequest,
    WorkflowRequest,
    WorkflowResponse,
)
from backend.orchestration.graph import build_workflow
from backend.orchestration.state import create_initial_state


class WorkflowNotFoundError(Exception):
    """Raised when a workflow ID does not exist."""


class InvalidWorkflowStateError(Exception):
    """Raised when an operation is invalid for the workflow state."""


class WorkflowService:
    """Manage workflow execution and approval through LangGraph."""

    def __init__(self, workflow: Any | None = None) -> None:
        """Initialize the service with one compiled workflow."""
        self.workflow = workflow if workflow is not None else build_workflow()

    @staticmethod
    def _config(workflow_id: str) -> dict[str, Any]:
        """Return the checkpoint configuration for a workflow."""
        return {
            "configurable": {
                "thread_id": workflow_id,
            }
        }

    def _get_state(self, workflow_id: str) -> dict[str, Any]:
        """Read the latest state saved by LangGraph."""
        snapshot = self.workflow.get_state(self._config(workflow_id))
        values = snapshot.values

        if not values:
            raise WorkflowNotFoundError(
                f"Workflow '{workflow_id}' was not found."
            )

        return values

    @staticmethod
    def _to_response(
        workflow_id: str,
        state: dict[str, Any],
    ) -> WorkflowResponse:
        """Convert LangGraph state into the public API response."""
        return WorkflowResponse(
            workflow_id=workflow_id,
            status=state.get("status", "pending"),
            agents_executed=state.get("agents_executed") or [],
            final_result=state.get("final_result"),
            error=state.get("error"),
            approval_status=state.get("approval_status"),
        )

    def start_workflow(
        self,
        request: WorkflowRequest,
    ) -> WorkflowResponse:
        """Create and execute a new workflow."""
        workflow_id = str(uuid4())

        initial_state = create_initial_state(
            workflow_id=workflow_id,
            task_id=request.task_id,
            user_request=request.user_request,
            context=request.context,
            session_id=request.session_id,
            max_retries=request.max_retries,
        )

        config = self._config(workflow_id)
        self.workflow.invoke(initial_state, config=config)

        final_state = self._get_state(workflow_id)
        return self._to_response(workflow_id, final_state)

    def get_workflow(self, workflow_id: str) -> WorkflowResponse:
        """Retrieve the latest workflow status and result."""
        state = self._get_state(workflow_id)
        return self._to_response(workflow_id, state)

    def submit_approval(
        self,
        workflow_id: str,
        approval: ApprovalRequest,
    ) -> WorkflowResponse:
        """Resume a workflow paused for human approval."""
        state = self._get_state(workflow_id)

        if state.get("status") != "waiting_for_approval":
            raise InvalidWorkflowStateError(
                "This workflow is not waiting for approval."
            )

        resume_data = {
            "decision": approval.decision,
            "comment": approval.comment,
        }

        self.workflow.invoke(
            Command(resume=resume_data),
            config=self._config(workflow_id),
        )

        updated_state = self._get_state(workflow_id)
        return self._to_response(workflow_id, updated_state)
