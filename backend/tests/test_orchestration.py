"""Tests for M7 workflow orchestration."""

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from backend.orchestration.graph import build_workflow, pause_for_approval
from backend.orchestration.nodes import WorkflowNodes
from backend.orchestration.routing import (
    route_after_agent,
    route_after_approval_gate,
)
from backend.orchestration.state import create_initial_state, WorkflowState


def test_workflow_graph_constructs_successfully():
    workflow = build_workflow()
    graph_nodes = workflow.get_graph().nodes

    expected_nodes = {
        "planning_agent", "research_agent", "analysis_agent",
        "decision_agent", "approval_gate", "pause_for_approval",
        "execution_tool", "response_agent", "save_memory",
        "handle_failure",
    }

    assert expected_nodes.issubset(set(graph_nodes))


def test_successful_agent_routes_to_next_agent():
    state = {"status": "running", "retry_attempts": {}, "max_retries": 2}
    result = route_after_agent(
        state, current_node="planning_agent",
        default_next="research_agent",
    )
    assert result == "research_agent"


def test_failed_agent_retries_within_limit():
    state = {
        "status": "failed",
        "retry_attempts": {"planning_agent": 1},
        "max_retries": 2,
    }
    result = route_after_agent(
        state, current_node="planning_agent",
        default_next="research_agent",
    )
    assert result == "planning_agent"


def test_failed_agent_stops_after_retry_limit():
    state = {
        "status": "failed",
        "retry_attempts": {"planning_agent": 3},
        "max_retries": 2,
    }
    result = route_after_agent(
        state, current_node="planning_agent",
        default_next="research_agent",
    )
    assert result == "handle_failure"


def test_approval_not_required_routes_to_response():
    state = {
        "status": "running",
        "requires_approval": False,
        "approval_status": "not_required",
    }
    assert route_after_approval_gate(state) == "response_agent"


def test_pending_approval_routes_to_pause():
    state = {
        "status": "waiting_for_approval",
        "requires_approval": True,
        "approval_status": "pending",
    }
    assert route_after_approval_gate(state) == "pause_for_approval"


def test_approved_request_routes_to_execution():
    state = {
        "status": "running",
        "requires_approval": True,
        "approval_status": "approved",
    }
    assert route_after_approval_gate(state) == "execution_tool"


def test_rejected_request_routes_to_response():
    state = {
        "status": "running",
        "requires_approval": True,
        "approval_status": "rejected",
    }
    assert route_after_approval_gate(state) == "response_agent"


def test_approval_gate_handles_rejection():
    nodes = WorkflowNodes()
    state = {
        "requires_approval": True,
        "approval_status": "rejected",
        "approval_comment": "Not approved by the user.",
    }
    result = nodes.approval_gate(state)

    assert result["status"] == "running"
    assert result["approval_status"] == "rejected"
    assert result["next_agent"] == "response_agent"


def run_approval_interrupt(decision):
    builder = StateGraph(WorkflowState)
    builder.add_node("pause_for_approval", pause_for_approval)
    builder.add_edge(START, "pause_for_approval")
    builder.add_edge("pause_for_approval", END)
    workflow = builder.compile(checkpointer=MemorySaver())

    config = {"configurable": {"thread_id": f"approval-test-{decision}"}}
    initial_state = create_initial_state(
        workflow_id="workflow-test",
        task_id="task-test",
        user_request="Test approval workflow",
    )

    paused_result = workflow.invoke(initial_state, config)
    assert paused_result["__interrupt__"]

    return workflow.invoke(
        Command(resume={"decision": decision}),
        config,
    )


def test_approval_interrupt_resumes_with_approved_decision():
    result = run_approval_interrupt("approved")
    assert result["approval_status"] == "approved"
    assert result["status"] == "running"


def test_approval_interrupt_resumes_with_rejected_decision():
    result = run_approval_interrupt("rejected")
    assert result["approval_status"] == "rejected"
    assert result["status"] == "running"


class FakeDecisionAgent:
    def execute(self, input_data):
        return {
            "status": "completed",
            "result": {"recommended_decision": "Option A"},
            "error": None,
        }


def test_decision_agent_sets_approval_pending_when_required():
    nodes = WorkflowNodes()
    nodes.deps.decision_agent = FakeDecisionAgent()

    state = create_initial_state(
        workflow_id="workflow-test",
        task_id="task-test",
        user_request="Choose an option",
        context={
            "requires_approval": True,
            "available_options": [
                {"name": "Option A", "cost": 5, "benefit": 10, "risk": 2}
            ],
        },
    )

    result = nodes.decision_agent(state)
    assert result["requires_approval"] is True
    assert result["approval_status"] == "pending"


def test_decision_agent_skips_approval_when_not_required():
    nodes = WorkflowNodes()
    nodes.deps.decision_agent = FakeDecisionAgent()

    state = create_initial_state(
        workflow_id="workflow-test",
        task_id="task-test",
        user_request="Choose an option",
        context={"requires_approval": False},
    )

    result = nodes.decision_agent(state)
    assert result["requires_approval"] is False
    assert result["approval_status"] == "not_required"


class FakeResponseAgent:
    def __init__(self):
        self.received_context = None

    def execute(self, input_data):
        self.received_context = input_data.context
        return {
            "task_id": input_data.task_id,
            "agent_name": "response_agent",
            "status": "completed",
            "result": {"summary": "Response generated using memory."},
            "error": None,
        }


def test_response_agent_receives_loaded_memory():
    nodes = WorkflowNodes()
    fake_agent = FakeResponseAgent()
    nodes.deps.response_agent = fake_agent

    memory_data = {
        "short_term": [{"content": "Previous user preference"}],
        "shared": [{"content": "Previous workflow result"}],
    }

    state = create_initial_state(
        workflow_id="memory-test",
        task_id="memory-task",
        user_request="Continue my previous task",
        context={"memory": memory_data},
    )

    result = nodes.response_agent(state)

    assert fake_agent.received_context["memory"] == memory_data
    assert result["final_result"]["summary"] == (
        "Response generated using memory."
    )

def test_response_agent_does_not_invent_recommendation_when_no_decision():
    nodes = WorkflowNodes()

    fake_agent = FakeResponseAgent()
    nodes.deps.response_agent = fake_agent

    state = create_initial_state(
        workflow_id="no-decision-test",
        task_id="no-decision-task",
        user_request="Analyze business performance and recommend actions.",
        context={},
    )

    state["analysis_result"] = {
        "key_findings": [
            "Sales changed by -16.00%",
            "Customer complaints: 18",
            "Customer satisfaction is 76%",
        ],
        "identified_problems": ["Sales have decreased"],
        "trends_and_patterns": ["Negative sales trend detected"],
        "analysis_summary": "Sales have decreased.",
    }

    state["decision_result"] = {
        "recommended_decision": "No decision available",
        "reasoning": (
            "No valid decision options with supporting cost, "
            "benefit, and risk data were provided."
        ),
    }

    result = nodes.response_agent(state)

    assert fake_agent.received_context is None
    assert result["final_result"]["recommendation"] is None
    assert "No recommendation is available." in (
        result["final_result"]["final_response"]
    )
    assert "Optimize Marketing & Retention" not in str(
        result["agent_outputs"]["response_agent"]
    )

    final_response = result["final_result"]["final_response"]

    assert "Sales changed by -16.00%" in final_response
    assert "Customer complaints: 18" in final_response
    assert "Sales have decreased" in final_response
    assert result["final_result"]["key_findings"] == (
        state["analysis_result"]["key_findings"]
    )
    assert result["final_result"]["recommendation"] is None

def test_decision_agent_generates_qualitative_suggestions_without_options():
    nodes = WorkflowNodes()

    state = create_initial_state(
        workflow_id="qualitative-decision-test",
        task_id="qualitative-decision-task",
        user_request=(
            "Analyze sales performance and recommend ways "
            "to improve customer retention."
        ),
        context={},
    )
    state["analysis_result"] = {
        "key_findings": ["Sales changed by -16.00%"],
        "identified_problems": ["Sales have decreased"],
        "trends_and_patterns": ["Negative sales trend detected"],
        "analysis_summary": "Sales have decreased.",
    }

    result = nodes.decision_agent(state)
    decision = result["decision_result"]

    assert result["status"] == "running"
    assert decision["evaluated_options"] == []
    assert "Investigate the sales decline" in decision["recommended_decision"]
    assert "customer" in decision["recommended_decision"].casefold()
    assert "No quantitative comparison was performed" in (
        decision["risks_and_benefits"]["comparison_note"]
    )
    assert "weighted scores were not evaluated" in decision["reasoning"]

def test_decision_agent_handles_plain_text_options_qualitatively():
    nodes = WorkflowNodes()

    state = create_initial_state(
        workflow_id="plain-text-options-test",
        task_id="plain-text-options-task",
        user_request="Recommend actions to improve sales and customer satisfaction.",
        context={
            "available_options": [
                "Improve digital marketing",
                "Provide customer loyalty offers",
                "Improve customer support",
            ],
            "evaluation_criteria": [
                "Expected sales improvement",
                "Customer satisfaction",
                "Implementation cost",
            ],
        },
    )

    state["analysis_result"] = {
        "key_findings": ["Sales changed by -16.00%"],
        "identified_problems": [
            "Sales have decreased",
            "Customer complaints are increasing",
            "Customer satisfaction is declining",
        ],
        "analysis_summary": "Sales and customer satisfaction need improvement.",
    }

    result = nodes.decision_agent(state)
    decision = result["decision_result"]
    recommendation = decision["recommended_decision"]

    assert result["status"] == "running"
    assert decision["evaluated_options"] == []

    assert "Improve digital marketing" in recommendation
    assert "Provide customer loyalty offers" in recommendation
    assert "Improve customer support" in recommendation

    assert "No quantitative comparison was performed" in (
        decision["risks_and_benefits"]["comparison_note"]
    )

def test_analysis_agent_receives_metrics_from_root_context():
    nodes = WorkflowNodes()
    nodes.deps.memory_manager = None

    state = create_initial_state(
        workflow_id="root-context-analysis-test",
        task_id="root-context-analysis-task",
        user_request="Analyze sales and customer metrics.",
        context={
            "previous_sales": 50000,
            "current_sales": 42000,
            "customer_complaints": 18,
            "customer_satisfaction": 76,
        },
    )

    result = nodes.analysis_agent(state)
    analysis = result["analysis_result"]

    assert "Sales decreased by 8000.00" in analysis["key_findings"]
    assert "Sales changed by -16.00%" in analysis["key_findings"]
    assert "Customer complaints: 18" in analysis["key_findings"]
    assert "Customer satisfaction is 76%" in analysis["key_findings"]
    assert "Sales have decreased" in analysis["identified_problems"]