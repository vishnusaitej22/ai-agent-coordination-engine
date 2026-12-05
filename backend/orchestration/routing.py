"""Conditional routing functions for the LangGraph workflow."""

from backend.orchestration.state import WorkflowState


def route_after_agent(
    state: WorkflowState,
    current_node: str,
    default_next: str,
) -> str:
    """Retry a failed node until its configured retry limit is exhausted."""

    if state.get("status") != "failed":
        return default_next

    attempts = (state.get("retry_attempts") or {}).get(current_node, 0)
    max_retries = state.get("max_retries", 2)

    if attempts <= max_retries:
        return current_node

    return "handle_failure"


def route_after_planning(state: WorkflowState) -> str:
    """Route after the Planning Agent."""
    return route_after_agent(
        state,
        current_node="planning_agent",
        default_next="research_agent",
    )


def route_after_research(state: WorkflowState) -> str:
    """Route after the Research Agent."""
    return route_after_agent(
        state,
        current_node="research_agent",
        default_next="analysis_agent",
    )


def route_after_analysis(state: WorkflowState) -> str:
    """Route after the Analysis Agent."""
    return route_after_agent(
        state,
        current_node="analysis_agent",
        default_next="decision_agent",
    )


def route_after_decision(state: WorkflowState) -> str:
    """Route after the Decision Agent."""
    return route_after_agent(
        state,
        current_node="decision_agent",
        default_next="approval_gate",
    )


def route_after_approval_gate(state: WorkflowState) -> str:
    """Route according to the human approval decision."""

    if state.get("status") == "failed":
        return "handle_failure"

    if not state.get("requires_approval", False):
        return "response_agent"

    approval_status = state.get("approval_status", "pending")

    if approval_status == "pending":
        return "pause_for_approval"

    if approval_status == "approved":
        return "execution_tool"

    # Rejected or otherwise not approved: do not execute the tool.
    return "response_agent"


def route_after_execution_tool(state: WorkflowState) -> str:
    """Retry execution failures or continue to response generation."""
    return route_after_agent(
        state,
        current_node="execution_tool",
        default_next="response_agent",
    )


def route_after_response(state: WorkflowState) -> str:
    """Retry response generation failures or save memory."""
    return route_after_agent(
        state,
        current_node="response_agent",
        default_next="save_memory",
    )
