"""LangGraph workflow construction and compilation."""

import logging
import os

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

logger = logging.getLogger(__name__)


def get_checkpointer():
    """Return configured LangGraph checkpointer (MemorySaver by default, optional PostgresSaver)."""
    mode = os.getenv("LANGGRAPH_CHECKPOINTER", "memory").strip().lower()
    if mode == "postgres":
        db_url = os.getenv("DATABASE_URL", "")
        if db_url.startswith("postgresql"):
            try:
                import psycopg
                from langgraph.checkpoint.postgres import PostgresSaver

                pg_conn_str = db_url.replace("postgresql+psycopg://", "postgresql://", 1)
                conn = psycopg.connect(pg_conn_str, autocommit=True)
                saver = PostgresSaver(conn)
                saver.setup()
                return saver
            except Exception as exc:
                logger.warning("PostgresSaver unavailable (%s); falling back to MemorySaver.", exc)
    return MemorySaver()

from backend.orchestration.nodes import WorkflowNodes
from backend.orchestration.routing import (
    route_after_analysis,
    route_after_approval_gate,
    route_after_decision,
    route_after_execution_tool,
    route_after_planning,
    route_after_research,
    route_after_response,
)
from backend.orchestration.state import WorkflowState


def pause_for_approval(state: WorkflowState) -> dict:
    """Pause execution until a human approves or rejects the request."""
    from langgraph.types import interrupt

    decision = interrupt(
        {
            "type": "approval_required",
            "workflow_id": state.get("workflow_id"),
            "task_id": state.get("task_id"),
            "user_request": state.get("user_request"),
            "message": "Human approval is required before tool execution.",
        }
    )

    approval_comment = None

    if isinstance(decision, dict):
        approval_status = str(decision.get("decision", "")).strip().lower()
        approval_comment = decision.get("comment")
    else:
        approval_status = str(decision).strip().lower()

    if approval_status not in {"approved", "rejected"}:
        raise ValueError("Approval decision must be 'approved' or 'rejected'.")

    return {
        "approval_status": approval_status,
        "approval_comment": approval_comment,
        "status": "running",
        "current_agent": "approval_gate",
    }


def build_workflow(deps=None, checkpointer=None):
    """Build and compile the AI Agent Coordination workflow."""

    nodes = WorkflowNodes(deps=deps)
    builder = StateGraph(WorkflowState)

    # Register workflow nodes.
    builder.add_node("load_memory", nodes.load_memory)
    builder.add_node("planning_agent", nodes.planning_agent)
    builder.add_node("research_agent", nodes.research_agent)
    builder.add_node("analysis_agent", nodes.analysis_agent)
    builder.add_node("decision_agent", nodes.decision_agent)
    builder.add_node("approval_gate", nodes.approval_gate)
    builder.add_node("pause_for_approval", pause_for_approval)
    builder.add_node("execution_tool", nodes.execution_tool)
    builder.add_node("response_agent", nodes.response_agent)
    builder.add_node("save_memory", nodes.save_memory)
    builder.add_node("handle_failure", nodes.handle_failure)

    # Workflow entry point -> load M6 memory context -> planning.
    builder.add_edge(START, "load_memory")
    builder.add_edge("load_memory", "planning_agent")

    # Planning -> Research.
    builder.add_conditional_edges(
        "planning_agent",
        route_after_planning,
        {
            "research_agent": "research_agent",
            "planning_agent": "planning_agent",
            "handle_failure": "handle_failure",
        },
    )

    # Research -> Analysis.
    builder.add_conditional_edges(
        "research_agent",
        route_after_research,
        {
            "analysis_agent": "analysis_agent",
            "research_agent": "research_agent",
            "handle_failure": "handle_failure",
        },
    )

    # Analysis -> Decision.
    builder.add_conditional_edges(
        "analysis_agent",
        route_after_analysis,
        {
            "decision_agent": "decision_agent",
            "analysis_agent": "analysis_agent",
            "handle_failure": "handle_failure",
        },
    )

    # Decision -> Approval Gate.
    builder.add_conditional_edges(
        "decision_agent",
        route_after_decision,
        {
            "approval_gate": "approval_gate",
            "decision_agent": "decision_agent",
            "handle_failure": "handle_failure",
        },
    )

    # Approval Gate -> Pause, Execution, or Response.
    builder.add_conditional_edges(
        "approval_gate",
        route_after_approval_gate,
        {
            "pause_for_approval": "pause_for_approval",
            "execution_tool": "execution_tool",
            "response_agent": "response_agent",
            "handle_failure": "handle_failure",
        },
    )

    # Wait for an external approval decision.
    builder.add_edge("pause_for_approval", "approval_gate")

    # Execution -> Response or retry/failure.
    builder.add_conditional_edges(
        "execution_tool",
        route_after_execution_tool,
        {
            "response_agent": "response_agent",
            "execution_tool": "execution_tool",
            "handle_failure": "handle_failure",
        },
    )

    # Response -> Save Memory or retry/failure.
    builder.add_conditional_edges(
        "response_agent",
        route_after_response,
        {
            "save_memory": "save_memory",
            "response_agent": "response_agent",
            "handle_failure": "handle_failure",
        },
    )

    # Terminal nodes.
    builder.add_edge("save_memory", END)
    builder.add_edge("handle_failure", END)

    workflow_checkpointer = checkpointer if checkpointer is not None else get_checkpointer()

    return builder.compile(checkpointer=workflow_checkpointer)


def create_workflow(deps=None, checkpointer=None):
    """Compatibility alias for building the workflow."""
    return build_workflow(deps=deps, checkpointer=checkpointer)
