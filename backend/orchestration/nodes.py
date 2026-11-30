        if not self.deps.memory_manager or state.get("status") != "completed":
            return {}

        final_result = state.get("final_result") or {}
        try:
            if state.get("session_id"):
                self.deps.memory_manager.save_short_term(
                    session_id=state["session_id"],
                    workflow_id=state["workflow_id"],
                    role="assistant",
                    content=str(final_result.get("summary") or final_result),
                    metadata={"task_id": state["task_id"]},
                )
            self.deps.memory_manager.save_workflow_summary(
                workflow_id=state["workflow_id"],
                user_request=state["user_request"],
                final_result=final_result,
                metadata={
                    "task_id": state["task_id"],
                    "agents_executed": state.get("agents_executed", []),
                },
            )
        except Exception as exc:
            logger.warning("Memory save failed for workflow %s: %s", state["workflow_id"], exc)
        return {}

    def handle_failure(self, state: WorkflowState) -> dict[str, Any]:
        """Terminal failure node after retries are exhausted."""
        error = state.get("error") or AgentError(
            code="WORKFLOW_FAILED",
            message="Workflow failed after exhausting retries.",
            agent_name=state.get("current_agent"),
            retryable=False,
        ).model_dump()
        return {"status": "failed", "error": error}
