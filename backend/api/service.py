"""Service layer connecting the FastAPI endpoints, LangGraph, DB persistence, and M6 memory."""

from __future__ import annotations

from typing import Any, Optional
from uuid import uuid4

from langgraph.types import Command

from backend.api.schemas import (
    AgentInfo,
    ApprovalRequest,
    WorkflowDetailResponse,
    WorkflowListResponse,
    WorkflowRequest,
    WorkflowResponse,
)
from backend.orchestration.graph import build_workflow
from backend.orchestration.nodes import WorkflowNodeDependencies
from backend.orchestration.state import create_initial_state
from backend.workflows.workflow_manager import AGENT_CATALOG, WorkflowManager


class WorkflowNotFoundError(Exception):
    """Raised when a workflow ID does not exist."""


class InvalidWorkflowStateError(Exception):
    """Raised when an operation is invalid for the workflow state."""


class WorkflowService:
    """Manage workflow execution, approval, monitoring, and memory access."""

    def __init__(
        self,
        workflow: Any | None = None,
        manager: Optional[WorkflowManager] = None,
        deps: Optional[WorkflowNodeDependencies] = None,
    ) -> None:
        """Initialize the service with one compiled workflow and optional DB manager."""
        self.deps = deps or WorkflowNodeDependencies()
        self.workflow = workflow if workflow is not None else build_workflow(deps=self.deps)
        self.manager = manager or WorkflowManager(persist_to_db=(workflow is None))
        self._tracked_ids: list[str] = []

    @staticmethod
    def _config(workflow_id: str) -> dict[str, Any]:
        """Return the checkpoint configuration for a workflow."""
        return {"configurable": {"thread_id": workflow_id}}

    def _get_state(self, workflow_id: str) -> dict[str, Any]:
        """Read the latest state saved by LangGraph."""
        snapshot = self.workflow.get_state(self._config(workflow_id))
        values = snapshot.values

        if not values:
            raise WorkflowNotFoundError(f"Workflow '{workflow_id}' was not found.")

        return values

    @staticmethod
    def _to_response(workflow_id: str, state: dict[str, Any]) -> WorkflowResponse:
        """Convert LangGraph state into the public Contract E API response."""
        return WorkflowResponse(
            workflow_id=workflow_id,
            status=state.get("status", "pending"),
            agents_executed=state.get("agents_executed") or [],
            final_result=state.get("final_result"),
            error=state.get("error"),
            approval_status=state.get("approval_status"),
        )

    @staticmethod
    def _to_detail_response(workflow_id: str, state: dict[str, Any]) -> WorkflowDetailResponse:
        """Convert LangGraph state into a detailed monitoring response."""
        return WorkflowDetailResponse(
            workflow_id=workflow_id,
            task_id=state.get("task_id"),
            user_request=state.get("user_request"),
            context=dict(state.get("context") or {}),
            status=state.get("status", "pending"),
            current_agent=state.get("current_agent"),
            agents_executed=state.get("agents_executed") or [],
            plan=state.get("plan"),
            research_result=state.get("research_result"),
            analysis_result=state.get("analysis_result"),
            decision_result=state.get("decision_result"),
            execution_result=state.get("execution_result"),
            agent_outputs=dict(state.get("agent_outputs") or {}),
            final_result=state.get("final_result"),
            error=state.get("error"),
            retry_count=int(state.get("retry_count") or 0),
            approval_status=state.get("approval_status"),
        )

    def start_workflow(self, request: WorkflowRequest) -> WorkflowResponse:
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
        if workflow_id not in self._tracked_ids:
            self._tracked_ids.append(workflow_id)
        self.manager.sync_state(workflow_id, final_state, workflow_type=request.workflow_type)
        return self._to_response(workflow_id, final_state)

    def get_workflow(self, workflow_id: str) -> WorkflowResponse:
        """Retrieve the latest workflow status and result."""
        try:
            state = self._get_state(workflow_id)
            return self._to_response(workflow_id, state)
        except WorkflowNotFoundError:
            persisted = self.manager.get_workflow_detail(workflow_id)
            if persisted is None:
                raise
            return WorkflowResponse(
                workflow_id=persisted.workflow_id,
                status=persisted.status,
                agents_executed=persisted.agents_executed,
                final_result=persisted.final_result,
                error=persisted.error,
                approval_status=persisted.approval_status,
            )

    def get_workflow_detail(self, workflow_id: str) -> WorkflowDetailResponse:
        """Retrieve full workflow details including intermediate agent outputs."""
        persisted = self.manager.get_workflow_detail(workflow_id)
        if persisted is not None:
            return persisted
        state = self._get_state(workflow_id)
        return self._to_detail_response(workflow_id, state)

    def list_workflows(
        self,
        status: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> WorkflowListResponse:
        """List workflows from DB or in-memory checkpoints."""
        items, total = self.manager.list_workflows(status=status, limit=limit, offset=offset)
        if total > 0 or self.manager.persist_to_db:
            return WorkflowListResponse(total=total, items=items)

        collected: list[WorkflowDetailResponse] = []
        for wf_id in reversed(self._tracked_ids):
            try:
                detail = self._to_detail_response(wf_id, self._get_state(wf_id))
                if not status or detail.status == status:
                    collected.append(detail)
            except WorkflowNotFoundError:
                continue
        return WorkflowListResponse(
            total=len(collected),
            items=collected[offset : offset + limit],
        )

    def submit_approval(
        self,
        workflow_id: str,
        approval: ApprovalRequest,
    ) -> WorkflowResponse:
        """Resume a workflow paused for human approval."""
        state = self._get_state(workflow_id)

        if state.get("status") != "waiting_for_approval":
            raise InvalidWorkflowStateError("This workflow is not waiting for approval.")

        resume_data = {
            "decision": approval.decision,
            "comment": approval.comment,
        }

        self.workflow.invoke(
            Command(resume=resume_data),
            config=self._config(workflow_id),
        )

        updated_state = self._get_state(workflow_id)
        self.manager.resolve_approval_record(
            workflow_id=workflow_id,
            decision=approval.decision,
            approver=approval.approver,
            comment=approval.comment,
        )
        self.manager.sync_state(workflow_id, updated_state)
        return self._to_response(workflow_id, updated_state)

    def cancel_workflow(self, workflow_id: str) -> WorkflowResponse:
        """Cancel a workflow that has not yet reached a terminal state."""
        try:
            state = self._get_state(workflow_id)
            current_status = state.get("status")
            if current_status in ("completed", "failed"):
                raise InvalidWorkflowStateError(
                    f"Cannot cancel workflow '{workflow_id}' in status '{current_status}'."
                )
            self.workflow.update_state(
                self._config(workflow_id),
                {
                    "status": "skipped",
                    "error": {
                        "code": "WORKFLOW_CANCELLED",
                        "message": "Workflow cancelled by user request.",
                    },
                },
            )
            updated = self._get_state(workflow_id)
            self.manager.mark_cancelled(workflow_id)
            return self._to_response(workflow_id, updated)
        except WorkflowNotFoundError:
            persisted = self.manager.get_workflow_detail(workflow_id)
            if persisted is None:
                raise
            if persisted.status in ("completed", "failed"):
                raise InvalidWorkflowStateError(
                    f"Cannot cancel workflow '{workflow_id}' in status '{persisted.status}'."
                )
            cancelled = self.manager.mark_cancelled(workflow_id)
            assert cancelled is not None
            return WorkflowResponse(
                workflow_id=cancelled.workflow_id,
                status=cancelled.status,
                agents_executed=cancelled.agents_executed,
                final_result=cancelled.final_result,
                error=cancelled.error,
                approval_status=cancelled.approval_status,
            )

    def _agents_map(self) -> dict[str, Any]:
        return {
            "planning_agent": self.deps.planning_agent,
            "research_agent": self.deps.research_agent,
            "analysis_agent": self.deps.analysis_agent,
            "decision_agent": self.deps.decision_agent,
            "response_agent": self.deps.response_agent,
        }

    def get_agent_catalog(self) -> list[AgentInfo]:
        """List registered specialized agents and latest status."""
        return self.manager.get_agent_catalog(agents_map=self._agents_map())

    def get_agent_status(self, agent_name: str) -> dict[str, Any]:
        """Get status and recent execution history for an agent."""
        if agent_name not in AGENT_CATALOG:
            raise WorkflowNotFoundError(f"Agent '{agent_name}' is not registered.")
        return self.manager.get_agent_status(agent_name, agents_map=self._agents_map())

    def get_short_term_memory(self, session_id: str, limit: int = 10) -> dict[str, Any]:
        """Retrieve short-term conversation memory via M6."""
        memory = self.deps.memory_manager
        if memory is None or not hasattr(memory, "get_short_term"):
            return {"session_id": session_id, "items": []}
        return {"session_id": session_id, "items": memory.get_short_term(session_id, limit=limit)}

    def get_shared_memory(self, workflow_id: str) -> dict[str, Any]:
        """Retrieve shared inter-agent memory via M6."""
        memory = self.deps.memory_manager
        if memory is None or not hasattr(memory, "get_shared_context"):
            return {"workflow_id": workflow_id, "shared_context": {}}
        return {"workflow_id": workflow_id, "shared_context": memory.get_shared_context(workflow_id)}

    def search_long_term_memory(
        self,
        query: str,
        top_k: int = 5,
        filters: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Search long-term semantic memory via M6."""
        memory = self.deps.memory_manager
        if memory is None or not hasattr(memory, "retrieve_long_term"):
            return {"query": query, "matches": []}
        matches = memory.retrieve_long_term(query=query, top_k=top_k, filters=filters)
        return {"query": query, "matches": matches}
