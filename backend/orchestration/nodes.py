"""LangGraph workflow node implementations."""

import logging
import sys
from pathlib import Path
from typing import Any
from collections.abc import Mapping

from M5.schemas import AgentError, AgentInput
from backend.orchestration.state import WorkflowState

logger = logging.getLogger(__name__)


class WorkflowNodeDependencies:
    """Optional dependencies injected into workflow nodes."""

    def __init__(
        self,
        planning_agent=None,
        research_agent=None,
        analysis_agent=None,
        decision_agent=None,
        response_agent=None,
        execution_tools=None,
        memory_manager=None,
    ):
        self.planning_agent = planning_agent
        self.research_agent = research_agent
        self.analysis_agent = analysis_agent
        self.decision_agent = decision_agent
        self.response_agent = response_agent
        self.execution_tools = execution_tools or {}
        self.memory_manager = memory_manager


class WorkflowNodes:
    """Implements the individual nodes used by the workflow graph."""

    def __init__(self, deps=None):
        self.deps = deps or WorkflowNodeDependencies()

        # Load the existing M5 agents without modifying their source files.
        m5_path = str(Path(__file__).resolve().parents[2] / "M5")
        if m5_path not in sys.path:
            sys.path.insert(0, m5_path)

        if self.deps.analysis_agent is None:
            try:
                from M5.analysis_agent import AnalysisAgent
                self.deps.analysis_agent = AnalysisAgent()
            except Exception:
                logger.exception("Could not initialize M5 AnalysisAgent")

        if self.deps.decision_agent is None:
            try:
                from M5.decision_agent import DecisionAgent
                self.deps.decision_agent = DecisionAgent()
            except Exception:
                logger.exception("Could not initialize M5 DecisionAgent")

        # Only explicitly approved M3 tools can be executed.
        if not self.deps.execution_tools:
            try:
                from M3_Tools.tools import (
                    calculate_total,
                    calculate_average,
                    calculate_percentage,
                    compare_values,
                    calculate_weighted_score,
                    evaluate_risk,
                    compare_options,
                )

                self.deps.execution_tools = {
                    "calculate_total": calculate_total,
                    "calculate_average": calculate_average,
                    "calculate_percentage": calculate_percentage,
                    "compare_values": compare_values,
                    "calculate_weighted_score": calculate_weighted_score,
                    "evaluate_risk": evaluate_risk,
                    "compare_options": compare_options,
                }
            except Exception:
                logger.exception("Could not load M3 execution tools")

    @staticmethod
    def _error(code: str, message: str, details=None) -> dict[str, Any]:
        """Create an error using the existing M5 AgentError contract."""
        return AgentError(
            code=code,
            message=message,
            details=details,
        ).model_dump()

    def _failure(
        self,
        state: WorkflowState,
        agent_name: str,
        exc: Exception,
        code: str = "AGENT_EXECUTION_FAILED",
    ) -> dict[str, Any]:
        """Create a consistent workflow failure update."""
        attempts = dict(state.get("retry_attempts") or {})
        attempts[agent_name] = attempts.get(agent_name, 0) + 1

        logger.exception(
            "Workflow node '%s' failed for task '%s'",
            agent_name,
            state.get("task_id"),
        )

        return {
            "status": "failed",
            "current_agent": agent_name,
            "retry_attempts": attempts,
            "retry_count": sum(attempts.values()),
            "error": self._error(
                code,
                f"{agent_name} could not complete its operation.",
                str(exc),
            ),
        }

    @staticmethod
    def _model_data(response):
        """Convert a Pydantic response or dictionary into a dictionary."""
        if hasattr(response, "model_dump"):
            return response.model_dump(mode="json")
        if isinstance(response, Mapping):
            return dict(response)
        raise TypeError("Agent response must be a dictionary or Pydantic model.")

    def _run_agent(
        self,
        agent,
        agent_name: str,
        state: WorkflowState,
        context_updates=None,
    ) -> dict[str, Any]:
        """Execute an agent through the common M5 AgentInput contract."""
        if agent is None:
            raise RuntimeError(f"{agent_name} is not configured.")

        context = dict(state.get("context") or {})
        context.update(context_updates or {})

        agent_input = AgentInput(
            task_id=state["task_id"],
            user_request=state["user_request"],
            context=context,
        )

        response = agent.execute(agent_input)
        response_data = self._model_data(response)

        if response_data.get("status") == "failed":
            error = response_data.get("error") or {}
            raise RuntimeError(
                error.get("message", f"{agent_name} returned a failed response.")
            )

        result = response_data.get("result") or {}
        if not isinstance(result, dict):
            raise TypeError(f"{agent_name} returned a non-dictionary result.")

        return result

    def planning_agent(self, state: WorkflowState) -> dict[str, Any]:
        """Run the M4 Planning Agent."""
        try:
            result = self._run_agent(
                self.deps.planning_agent,
                "planning_agent",
                state,
            )
            return {
                "plan": result,
                "current_agent": "planning_agent",
                "next_agent": "research_agent",
                "agents_executed": state.get("agents_executed", []) + [
                    "planning_agent"
                ],
                "status": "running",
                "error": None,
            }
        except Exception as exc:
            return self._failure(state, "planning_agent", exc)

    def research_agent(self, state: WorkflowState) -> dict[str, Any]:
        """Run the M4 Research Agent."""
        try:
            result = self._run_agent(
                self.deps.research_agent,
                "research_agent",
                state,
                {"plan": state.get("plan")},
            )
            return {
                "research_result": result,
                "current_agent": "research_agent",
                "next_agent": "analysis_agent",
                "agents_executed": state.get("agents_executed", []) + [
                    "research_agent"
                ],
                "status": "running",
                "error": None,
            }
        except Exception as exc:
            return self._failure(state, "research_agent", exc)

    def analysis_agent(self, state: WorkflowState) -> dict[str, Any]:
        """Run the existing M5 Analysis Agent."""
        try:
            result = self._run_agent(
                self.deps.analysis_agent,
                "analysis_agent",
                state,
                {"research_data": state.get("research_result") or {}},
            )
            return {
                "analysis_result": result,
                "current_agent": "analysis_agent",
                "next_agent": "decision_agent",
                "agents_executed": state.get("agents_executed", []) + [
                    "analysis_agent"
                ],
                "status": "running",
                "error": None,
            }
        except Exception as exc:
            return self._failure(state, "analysis_agent", exc)

    def decision_agent(self, state: WorkflowState) -> dict[str, Any]:
        """Run the existing M5 Decision Agent."""
        try:
            result = self._run_agent(
                self.deps.decision_agent,
                "decision_agent",
                state,
                {
                    "analysis_result": state.get("analysis_result") or {},
                    "available_options": (
                        state.get("context", {}).get("available_options", [])
                    ),
                    "evaluation_criteria": (
                        state.get("context", {}).get("evaluation_criteria", {})
                    ),
                },
            )
            return {
                "decision_result": result,
                "requires_approval": (
                    state.get("context", {}).get("requires_approval", False)
                ),
                 "approval_status": (
                    "pending"
                    if state.get("context", {}).get("requires_approval", False)
                    else "not_required"
                ),
                "current_agent": "decision_agent",
            }
        except Exception as exc:
            return self._failure(state, "decision_agent", exc)

    def approval_gate(self, state: WorkflowState) -> dict[str, Any]:
        """Check whether human approval is required."""
        if not state.get("requires_approval", False):
            return {
                "approval_status": "not_required",
                "status": "running",
                "next_agent": "response_agent",
            }

        approval_status = state.get("approval_status", "pending")

        if approval_status == "approved":
            return {
                "status": "running",
                "next_agent": "execution_tool",
            }

        if approval_status == "pending":
            return {
                "status": "waiting_for_approval",
                "next_agent": "pause_for_approval",
            }

        return {
            "status": "running",
            "approval_status": "rejected",
            "next_agent": "response_agent",
        }

    def execution_tool(self, state: WorkflowState) -> dict[str, Any]:
        """Execute an explicitly allowlisted M3 tool."""
        request = (state.get("context") or {}).get("execution_tool")

        if not request:
            return {
                "execution_result": {
                    "skipped": True,
                    "reason": "No execution tool was requested.",
                },
                "status": "running",
                "next_agent": "response_agent",
            }

        try:
            if not isinstance(request, dict):
                raise TypeError("execution_tool must be a dictionary.")

            tool_name = request.get("tool")
            parameters = request.get("parameters", {})

            if tool_name not in self.deps.execution_tools:
                raise ValueError(f"Tool '{tool_name}' is not allowlisted.")

            if not isinstance(parameters, dict):
                raise TypeError("Tool parameters must be a dictionary.")

            tool_function = self.deps.execution_tools[tool_name]
            result = tool_function(**parameters)

            return {
                "execution_result": {
                    "tool": tool_name,
                    "status": "success",
                    "result": result,
                    "error": None,
                },
                "current_agent": "execution_tool",
                "next_agent": "response_agent",
                "agents_executed": state.get("agents_executed", []) + [
                    "execution_tool"
                ],
                "status": "running",
                "error": None,
            }

        except Exception as exc:
            return self._failure(
                state,
                "execution_tool",
                exc,
                "EXECUTION_TOOL_FAILED",
            )

    def response_agent(self, state: WorkflowState) -> dict[str, Any]:
        """Generate the final user-facing response using the M2 agent."""
        try:
            context = {
                "plan": state.get("plan"),
                "research_result": state.get("research_result"),
                "analysis_result": state.get("analysis_result"),
                "decision_result": state.get("decision_result"),
                "execution_result": state.get("execution_result"),
                "agents_executed": state.get("agents_executed", []),
            }

            result = self._run_agent(
                self.deps.response_agent,
                "response_agent",
                state,
                context,
            )

            return {
                "final_result": result,
                "current_agent": "response_agent",
                "next_agent": "save_memory",
                "agents_executed": state.get("agents_executed", []) + [
                    "response_agent"
                ],
                "status": "completed",
                "error": None,
            }

        except Exception as exc:
            return self._failure(
                state,
                "response_agent",
                exc,
                "RESPONSE_GENERATION_FAILED",
            )

    def save_memory(self, state: WorkflowState) -> dict[str, Any]:
        """Save the completed workflow when an M6 memory manager is available."""
        if (
            not self.deps.memory_manager
            or state.get("status") != "completed"
        ):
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
            logger.warning(
                "Memory save failed for workflow %s: %s",
                state["workflow_id"],
                exc,
            )

        return {}

    def handle_failure(self, state: WorkflowState) -> dict[str, Any]:
        """Terminal failure node after retries are exhausted."""
        error = state.get("error") or self._error(
            "WORKFLOW_FAILED",
            "Workflow failed after exhausting retries.",
        )

        return {
            "status": "failed",
            "error": error,
        }
