def route_after_planning(state: WorkflowState) -> str:
    """Conditional edge after Planning Agent."""
    return route_after_agent(state, current_node="planning_agent", default_next="research_agent")


def route_after_research(state: WorkflowState) -> str:
    """Conditional edge after Research Agent."""
    return route_after_agent(state, current_node="research_agent", default_next="analysis_agent")


def route_after_analysis(state: WorkflowState) -> str:
    """Conditional edge after Analysis Agent."""
    return route_after_agent(state, current_node="analysis_agent", default_next="decision_agent")


def route_after_decision(state: WorkflowState) -> str:
    """Conditional edge after Decision Agent."""
    return route_after_agent(state, current_node="decision_agent", default_next="approval_gate")


def route_after_approval_gate(state: WorkflowState) -> str:
    """Route to pause for human approval, run execution tool, or proceed to response."""
    if not state.get("requires_approval", False):
        return "response_agent"

    approval_status = state.get("approval_status", "pending")
    if approval_status == "pending":
        return "pause_for_approval"
    if approval_status == "approved":
        return "execution_tool"
    # Rejected -> skip external tool execution and let response_agent summarize outcome.
    return "response_agent"
