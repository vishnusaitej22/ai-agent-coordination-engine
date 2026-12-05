"""High-level LangGraph business workflow runner."""

from __future__ import annotations

from typing import Any, Optional

from langgraph.types import Command

from backend.orchestration.graph import build_workflow
from backend.orchestration.nodes import WorkflowNodeDependencies
from backend.orchestration.state import WorkflowState, create_initial_state


class BusinessWorkflowRunner:
    """Encapsulates LangGraph execution and human-in-the-loop resume."""

    def __init__(
        self,
        deps: Optional[WorkflowNodeDependencies] = None,
        checkpointer: Any = None,
    ) -> None:
        self.deps = deps or WorkflowNodeDependencies()
        self.graph = build_workflow(deps=self.deps, checkpointer=checkpointer)

    @staticmethod
    def config_for(workflow_id: str) -> dict[str, Any]:
        """Return LangGraph thread configuration keyed by workflow_id."""
        return {"configurable": {"thread_id": workflow_id}}

    def run(
        self,
        workflow_id: str,
        task_id: str,
        user_request: str,
        context: Optional[dict[str, Any]] = None,
        session_id: Optional[str] = None,
        max_retries: int = 2,
    ) -> WorkflowState:
        """Start and run a new business workflow."""
        initial_state = create_initial_state(
            workflow_id=workflow_id,
            task_id=task_id,
            user_request=user_request,
            context=context,
            session_id=session_id,
            max_retries=max_retries,
        )
        config = self.config_for(workflow_id)
        self.graph.invoke(initial_state, config=config)
        return self.get_state(workflow_id)

    def resume_approval(
        self,
        workflow_id: str,
        decision: str,
        comment: Optional[str] = None,
    ) -> WorkflowState:
        """Resume a paused workflow using LangGraph Command(resume=...)."""
        config = self.config_for(workflow_id)
        self.graph.invoke(
            Command(resume={"decision": decision, "comment": comment}),
            config=config,
        )
        return self.get_state(workflow_id)

    def get_state(self, workflow_id: str) -> WorkflowState:
        """Read the latest persisted LangGraph checkpoint state."""
        snapshot = self.graph.get_state(self.config_for(workflow_id))
        return snapshot.values  # type: ignore[return-value]
