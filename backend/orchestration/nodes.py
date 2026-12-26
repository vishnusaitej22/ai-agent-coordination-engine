"""LangGraph workflow node implementations."""

from __future__ import annotations

from collections.abc import Mapping
import importlib
import logging
from pathlib import Path
import sys
from typing import Any, Optional, Protocol, runtime_checkable

from M5.schemas import AgentError, AgentInput, AgentResponse
from backend.orchestration.state import WorkflowState

logger = logging.getLogger(__name__)


@runtime_checkable
class AgentProtocol(Protocol):
    """Common interface agreed across M1, M2, M4, M5, and M7."""

    def execute(self, input_data: AgentInput | dict[str, Any]) -> AgentResponse | dict[str, Any]:
        """Execute the agent task and return a structured AgentResponse."""


@runtime_checkable
class MemoryManagerProtocol(Protocol):
    """Confirmed M6 memory integration interface."""

    def load_context(
        self,
        workflow_id: str,
        session_id: Optional[str],
        query: str,
        top_k: int = 5,
    ) -> dict[str, Any]:
        """Retrieve short-term, shared, and long-term memory for workflow startup."""

    def save_short_term(
        self,
        session_id: str,
        workflow_id: str,
        role: str,
        content: str,
        metadata: Optional[dict[str, Any]] = None,
    ) -> None:
        """Persist a short-term conversational entry."""

    def save_shared_output(
        self,
        workflow_id: str,
        agent_name: str,
        response: Any,
    ) -> None:
        """Persist a complete agent response into shared workflow memory."""

    def save_workflow_summary(
        self,
        workflow_id: str,
        user_request: str,
        final_result: dict[str, Any],
        metadata: Optional[dict[str, Any]] = None,
    ) -> Any:
        """Store completed workflow findings in long-term memory."""


class _FallbackMemoryManager:
    """In-memory M6 fallback used when M6 or ChromaDB is unavailable."""

    def __init__(self) -> None:
        self._short_term: dict[str, list[dict[str, Any]]] = {}
        self._shared: dict[str, dict[str, Any]] = {}
        self._long_term: list[dict[str, Any]] = []

    def load_context(
        self,
        workflow_id: str,
        session_id: Optional[str],
        query: str,
        top_k: int = 5,
    ) -> dict[str, Any]:
        return {
            "short_term_history": self.get_short_term(session_id) if session_id else [],
            "shared_context": self.get_shared_context(workflow_id),
            "long_term_matches": self.retrieve_long_term(query=query, top_k=top_k),
        }

    def save_short_term(
        self,
        session_id: str,
        workflow_id: str,
        role: str,
        content: str,
        metadata: Optional[dict[str, Any]] = None,
    ) -> None:
        self._short_term.setdefault(session_id, []).append(
            {
                "workflow_id": workflow_id,
                "role": role,
                "content": content,
                "metadata": metadata or {},
            }
        )

    def get_short_term(self, session_id: str, limit: int = 10) -> list[dict[str, Any]]:
        return list(self._short_term.get(session_id, [])[-limit:])

    def save_shared_output(
        self,
        workflow_id: str,
        agent_name: str,
        response: Any,
    ) -> None:
        payload = response.model_dump(mode="json") if hasattr(response, "model_dump") else dict(response)
        self._shared.setdefault(workflow_id, {})[agent_name] = payload

    def get_shared_context(self, workflow_id: str) -> dict[str, Any]:
        return dict(self._shared.get(workflow_id, {}))

    def save_workflow_summary(
        self,
        workflow_id: str,
        user_request: str,
        final_result: dict[str, Any],
        metadata: Optional[dict[str, Any]] = None,
    ) -> str:
        self._long_term.append(
            {
                "id": workflow_id,
                "document": user_request,
                "final_result": final_result,
                "metadata": metadata or {},
            }
        )
        return workflow_id

    def retrieve_long_term(
        self,
        query: str,
        top_k: int = 5,
        filters: Optional[dict[str, Any]] = None,
    ) -> list[dict[str, Any]]:
        terms = {t for t in query.lower().split() if len(t) > 2}
        matches = []
        for item in reversed(self._long_term):
            text = f"{item.get('document', '')} {item.get('final_result', '')}".lower()
            if not terms or any(term in text for term in terms):
                matches.append(item)
            if len(matches) >= top_k:
                break
        return matches


class _FallbackPlanningAgent:
    """Contract-compliant Planning Agent fallback until M4 PlanningAgent is merged."""

    is_mock = True

    def execute(self, input_data: AgentInput) -> AgentResponse:
        return AgentResponse(
            task_id=input_data.task_id,
            agent_name="planning_agent",
            status="completed",
            result={
                "objective": input_data.user_request,
                "steps": [
                    {"step": 1, "title": "Gather relevant evidence", "agent": "research_agent"},
                    {"step": 2, "title": "Analyze metrics and trends", "agent": "analysis_agent"},
                    {"step": 3, "title": "Evaluate options and recommend", "agent": "decision_agent"},
                ],
                "criteria": ["benefit", "cost", "risk"],
            },
            next_agent="research_agent",
            error=None,
        )


class _FallbackResearchAgent:
    """Contract-compliant Research Agent fallback until M4 ResearchAgent is merged."""

    is_mock = True

    def execute(self, input_data: AgentInput) -> AgentResponse:
        ctx = input_data.context or {}
        supplied_data = ctx.get("research_data")
        if isinstance(supplied_data, dict) and supplied_data:
            research_payload = dict(supplied_data)
        else:
            research_payload = {
                "query": input_data.user_request,
                "findings": [],
                "evidence_summary": [],
                "evidence_count": 0,
                "limitations": [
                    "No research data or supporting evidence was supplied.",
                    "No business metrics or decision options were assumed.",
                ],
            }

        return AgentResponse(
            task_id=input_data.task_id,
            agent_name="research_agent",
            status="completed",
            result=research_payload,
            next_agent="analysis_agent",
            error=None,
        )


class _FallbackResponseAgent:
    """Contract-compliant Response Agent fallback when no LLM provider is configured."""

    is_mock = True

    def execute(self, input_data: AgentInput) -> AgentResponse:
        ctx = input_data.context or {}
        analysis = ctx.get("analysis_result") or {}
        decision = ctx.get("decision_result") or {}
        execution = ctx.get("execution_result")

        recommendation = decision.get("recommended_decision") or decision.get("recommended_option")
        reasoning = decision.get("reasoning")
        summary = analysis.get("analysis_summary") or f"Completed workflow for: {input_data.user_request}"

        return AgentResponse(
            task_id=input_data.task_id,
            agent_name="response_agent",
            status="completed",
            result={
                "summary": summary,
                "key_findings": analysis.get("key_findings", []),
                "recommendation": recommendation,
                "supporting_reasons": reasoning,
                "execution_result": execution,
            },
            next_agent=None,
            error=None,
        )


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
        self.execution_tools = execution_tools if execution_tools is not None else {}
        self.memory_manager = memory_manager


def _try_load_agent(module_path: str, class_name: str):
    """Attempt to import and instantiate a specialized agent if present."""
    try:
        mod = importlib.import_module(module_path)
        cls = getattr(mod, class_name, None)
        return cls() if cls is not None else None
    except Exception:
        logger.exception(
            "Failed to load %s from %s; using fallback",
            class_name,
            module_path,
        )
        return None


def _try_load_response_agent():
    """Load M2's ResponseAgent when an LLM provider is configured."""
    try:
        from backend.agents.response_agent import ResponseAgent
        from backend.core.llm_config import get_llm

        llm = get_llm()
        return ResponseAgent(
            input_schema=AgentInput,
            response_schema=AgentResponse,
            error_schema=AgentError,
            llm=llm,
        )
    except Exception:
        return None


def _try_load_memory_manager():
    """Load M6's MemoryManager, falling back to an in-memory adapter if unavailable."""
    try:
        from backend.memory.memory_manager import MemoryManager

        return MemoryManager()
    except Exception as exc:
        logger.warning("Falling back to in-memory M6 adapter: %s", exc)
        return _FallbackMemoryManager()


class WorkflowNodes:
    """Implements the individual nodes used by the workflow graph."""

    def __init__(self, deps=None):
        self.deps = deps or WorkflowNodeDependencies()

        # Load the existing M5 agents without modifying their source files.
        m5_path = str(Path(__file__).resolve().parents[2] / "M5")
        if m5_path not in sys.path:
            sys.path.insert(0, m5_path)

        if self.deps.planning_agent is None:
            self.deps.planning_agent = (
                _try_load_agent("backend.agents.planning_agent", "PlanningAgent")
                or _FallbackPlanningAgent()
            )

        if self.deps.research_agent is None:
            self.deps.research_agent = (
                _try_load_agent("backend.agents.research_agent", "ResearchAgent")
                or _FallbackResearchAgent()
            )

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

        if self.deps.response_agent is None:
            self.deps.response_agent = _try_load_response_agent() or _FallbackResponseAgent()

        if self.deps.memory_manager is None:
            self.deps.memory_manager = _try_load_memory_manager()

        # Load explicitly allowlisted M3 tools from backend/tools and M3_Tools.
        if not self.deps.execution_tools:
            tools: dict[str, Any] = {}
            try:
                from backend.tools.tool_registry import TOOL_REGISTRY

                tools.update(TOOL_REGISTRY)
            except Exception:
                logger.warning("Could not load backend.tools.tool_registry")

            try:
                from M3_Tools.tools import (
                    calculate_average,
                    calculate_percentage,
                    calculate_total,
                    calculate_weighted_score,
                    compare_options,
                    compare_values,
                    evaluate_risk,
                )

                tools.setdefault("calculate_total", calculate_total)
                tools.setdefault("calculate_average", calculate_average)
                tools.setdefault("calculate_percentage", calculate_percentage)
                tools.setdefault("compare_values", compare_values)
                tools.setdefault("calculate_weighted_score", calculate_weighted_score)
                tools.setdefault("evaluate_risk", evaluate_risk)
                tools.setdefault("compare_options", compare_options)
            except Exception:
                logger.warning("Could not load M3_Tools.tools")

            self.deps.execution_tools = tools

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

        error_payload = self._error(
            code,
            f"{agent_name} could not complete its operation.",
            str(exc),
        )
        error_payload["agent_name"] = agent_name
        error_payload["retry_attempt"] = attempts[agent_name]

        return {
            "status": "failed",
            "current_agent": agent_name,
            "retry_attempts": attempts,
            "retry_count": sum(attempts.values()),
            "error": error_payload,
        }

    @staticmethod
    def _model_data(response):
        """Convert a Pydantic response or dictionary into a dictionary."""
        if hasattr(response, "model_dump"):
            return response.model_dump(mode="json")
        if isinstance(response, Mapping):
            return dict(response)
        raise TypeError("Agent response must be a dictionary or Pydantic model.")

    def _run_agent_with_response(
        self,
        agent,
        agent_name: str,
        state: WorkflowState,
        context_updates=None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Execute an agent through AgentInput and return (result, full_response_dict)."""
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
        response_data.setdefault("task_id", state["task_id"])
        response_data.setdefault("agent_name", agent_name)

        if response_data.get("status") == "failed":
            error = response_data.get("error") or {}
            raise RuntimeError(
                error.get("message", f"{agent_name} returned a failed response.")
            )

        result = response_data.get("result") or {}
        if not isinstance(result, dict):
            raise TypeError(f"{agent_name} returned a non-dictionary result.")

        if self.deps.memory_manager:
            try:
                self.deps.memory_manager.save_shared_output(
                    workflow_id=state["workflow_id"],
                    agent_name=agent_name,
                    response=response_data,
                )
            except Exception as exc:
                logger.warning("Shared memory write failed for %s: %s", agent_name, exc)

        return result, response_data

    def _run_agent(
        self,
        agent,
        agent_name: str,
        state: WorkflowState,
        context_updates=None,
    ) -> dict[str, Any]:
        """Backward-compatible helper returning only the agent result dictionary."""
        result, _ = self._run_agent_with_response(agent, agent_name, state, context_updates)
        return result

    @staticmethod
    def _record_execution(
        state: WorkflowState,
        agent_name: str,
        response_data: dict[str, Any],
    ) -> tuple[list[str], dict[str, Any]]:
        """Append executed agent name and store full response in agent_outputs."""
        executed = list(state.get("agents_executed") or [])
        if agent_name not in executed:
            executed.append(agent_name)
        outputs = dict(state.get("agent_outputs") or {})
        outputs[agent_name] = response_data
        return executed, outputs

    def load_memory(self, state: WorkflowState) -> dict[str, Any]:
        """Load short-term, shared, and long-term memory from M6 into state.context."""
        if not self.deps.memory_manager:
            return {"status": "running"}

        try:
            memory_ctx = self.deps.memory_manager.load_context(
                workflow_id=state["workflow_id"],
                session_id=state.get("session_id"),
                query=state["user_request"],
            )
            if state.get("session_id"):
                self.deps.memory_manager.save_short_term(
                    session_id=state["session_id"],
                    workflow_id=state["workflow_id"],
                    role="user",
                    content=state["user_request"],
                    metadata={"task_id": state["task_id"]},
                )
        except Exception as exc:
            logger.warning("Memory load failed for workflow %s: %s", state["workflow_id"], exc)
            memory_ctx = {}

        updated_context = dict(state.get("context") or {})
        updated_context["memory"] = memory_ctx
        return {"context": updated_context, "status": "running", "error": None}

    def planning_agent(self, state: WorkflowState) -> dict[str, Any]:
        """Run the M4 Planning Agent."""
        try:
            result, response_data = self._run_agent_with_response(
                self.deps.planning_agent,
                "planning_agent",
                state,
            )
            executed, outputs = self._record_execution(state, "planning_agent", response_data)
            return {
                "plan": result,
                "current_agent": "planning_agent",
                "next_agent": "research_agent",
                "agents_executed": executed,
                "agent_outputs": outputs,
                "status": "running",
                "error": None,
            }
        except Exception as exc:
            return self._failure(state, "planning_agent", exc)

    def research_agent(self, state: WorkflowState) -> dict[str, Any]:
        """Run the M4 Research Agent."""
        try:
            result, response_data = self._run_agent_with_response(
                self.deps.research_agent,
                "research_agent",
                state,
                {"plan": state.get("plan")},
            )
            executed, outputs = self._record_execution(state, "research_agent", response_data)
            return {
                "research_result": result,
                "current_agent": "research_agent",
                "next_agent": "analysis_agent",
                "agents_executed": executed,
                "agent_outputs": outputs,
                "status": "running",
                "error": None,
            }
        except Exception as exc:
            return self._failure(state, "research_agent", exc)

    def analysis_agent(self, state: WorkflowState) -> dict[str, Any]:
        """Run the existing M5 Analysis Agent."""
        try:
            ctx = state.get("context") or {}
            research_result = state.get("research_result") or {}
            research_data = (
                research_result.get("research_data")
                or ctx.get("research_data")
                or {
                    key: ctx[key]
                    for key in (
                        "previous_sales",
                        "current_sales",
                        "customer_complaints",
                        "customer_satisfaction",
                    )
                    if key in ctx
                }
            )
            result, response_data = self._run_agent_with_response(
                self.deps.analysis_agent,
                "analysis_agent",
                state,
                {"research_data": research_data},
            )
            executed, outputs = self._record_execution(state, "analysis_agent", response_data)
            return {
                "analysis_result": result,
                "current_agent": "analysis_agent",
                "next_agent": "decision_agent",
                "agents_executed": executed,
                "agent_outputs": outputs,
                "status": "running",
                "error": None,
            }
        except Exception as exc:
            return self._failure(state, "analysis_agent", exc)


    def decision_agent(self, state: WorkflowState) -> dict[str, Any]:
        """Run the existing M5 Decision Agent."""
        try:
            ctx = state.get("context") or {}
            research = state.get("research_result") or {}

            options = ctx.get("available_options")

            if not options:
                options = research.get("suggested_options") or []

            # Separate qualitative text options from M5's scored dictionary options.
            qualitative_options = []

            if isinstance(options, list) and options and all(
                isinstance(option, str) for option in options
            ):
                qualitative_options = options
                options = []

            # Generate qualitative suggestions when no scored options exist.
            # These suggestions are grounded in analysis findings and are not
            # presented as numerically evaluated decisions.
            if not options:
                analysis = state.get("analysis_result") or {}
                problems = analysis.get("identified_problems") or []
                findings = analysis.get("key_findings") or []
                request = str(state.get("user_request") or "").casefold()

                suggestions = []

                for option in qualitative_options:
                    suggestions.append(
                        f"Consider '{option}'. Assess its actual cost, expected benefit, "
                        "and risks before implementation."
                    )

                for problem in problems:
                    text = str(problem).casefold()

                    if "sales" in text and any(
                        word in text for word in ("decreas", "declin", "drop", "fall")
                    ):
                        suggestions.append(
                            "Investigate the sales decline by reviewing recent "
                            "sales trends, customer segments, and business changes."
                        )

                    if "complaint" in text:
                        suggestions.append(
                            "Review customer complaint categories, resolve recurring "
                            "issues, and follow up with affected customers."
                        )

                    if "satisfaction" in text:
                        suggestions.append(
                            "Collect customer feedback and address the issues "
                            "affecting customer satisfaction."
                        )

                if "retention" in request:
                    suggestions.append(
                        "Identify customers who may be at risk of leaving and "
                        "follow up with them using feedback-led support."
                    )

                if not suggestions:
                    suggestions.append(
                        "Review the identified problems and key findings, "
                        "prioritize the most important issue, and monitor the "
                        "results of corrective actions."
                    )

                # Remove duplicate suggestions while preserving their order.
                suggestions = list(dict.fromkeys(suggestions))

                recommendation = "Suggested actions: " + " ".join(suggestions)
                reasoning = (
                    "These qualitative suggestions are based on the available "
                    "analysis findings and the user's request. No quantitatively "
                    "scored decision options were supplied, so costs, benefits, "
                    "risks, and weighted scores were not evaluated."
                )

                result = {
                    "evaluated_options": [],
                    "risks_and_benefits": {
                        "options": [],
                        "comparison_note": (
                            "No quantitative comparison was performed because "
                            "no quantitatively scored decision options were supplied."
                        ),
                    },
                    "recommended_decision": recommendation,
                    "reasoning": reasoning,
                }

                response_data = {
                    "task_id": state["task_id"],
                    "agent_name": "decision_agent",
                    "status": "completed",
                    "result": result,
                    "error": None,
                }

                executed, outputs = self._record_execution(
                    state, "decision_agent", response_data
                )

                requires_approval = bool(
                    ctx.get("requires_approval")
                    or ctx.get("require_approval")
                )

                return {
                    "decision_result": result,
                    "requires_approval": requires_approval,
                    "approval_status": (
                        "pending" if requires_approval else "not_required"
                    ),
                    "current_agent": "decision_agent",
                    "next_agent": "approval_gate",
                    "agents_executed": executed,
                    "agent_outputs": outputs,
                    "status": "running",
                    "error": None,
                }

            result, response_data = self._run_agent_with_response(
                self.deps.decision_agent,
                "decision_agent",
                state,
                {
                    "analysis_result": state.get("analysis_result") or {},
                    "available_options": options,
                    "evaluation_criteria": ctx.get("evaluation_criteria", {}),
                },
            )

            executed, outputs = self._record_execution(
                state, "decision_agent", response_data
            )

            requires_approval = bool(
                ctx.get("requires_approval")
                or ctx.get("require_approval")
            )

            return {
                "decision_result": result,
                "requires_approval": requires_approval,
                "approval_status": (
                    "pending" if requires_approval else "not_required"
                ),
                "current_agent": "decision_agent",
                "next_agent": "approval_gate",
                "agents_executed": executed,
                "agent_outputs": outputs,
                "status": "running",
                "error": None,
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
        ctx = state.get("context") or {}
        decision = state.get("decision_result") or {}
        request = ctx.get("execution_tool") or decision.get("recommended_action")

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

            tool_name = request.get("tool") or request.get("tool_name")
            parameters = request.get("parameters") if "parameters" in request else request.get("payload", {})

            if tool_name not in self.deps.execution_tools:
                raise ValueError(f"Tool '{tool_name}' is not allowlisted.")

            if not isinstance(parameters, dict):
                raise TypeError("Tool parameters must be a dictionary.")

            tool_function = self.deps.execution_tools[tool_name]
            result = tool_function(**parameters)

            executed = list(state.get("agents_executed") or [])
            if "execution_tool" not in executed:
                executed.append("execution_tool")

            return {
                "execution_result": {
                    "tool": tool_name,
                    "status": "success",
                    "result": result,
                    "error": None,
                },
                "current_agent": "execution_tool",
                "next_agent": "response_agent",
                "agents_executed": executed,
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
        """Generate a final response without inventing unavailable decisions."""
        try:
            decision = state.get("decision_result") or {}
            recommendation = (
                decision.get("recommended_decision")
                or decision.get("recommended_option")
            )

            if (
                isinstance(recommendation, str)
                and recommendation.strip().casefold() == "no decision available"
            ):
                reasoning = decision.get("reasoning") or (
                    "No valid decision options with supporting cost, "
                    "benefit, and risk data were provided."
                )

                analysis = state.get("analysis_result") or {}
                key_findings = analysis.get("key_findings") or []
                identified_problems = analysis.get("identified_problems") or []
                trends = analysis.get("trends_and_patterns") or []
                summary = analysis.get("analysis_summary") or (
                    "The supplied business data was analyzed."
                )

                final_response = (
                    f"**Analysis Summary**\n{summary}\n\n"
                    "**Key Findings**\n"
                    + (
                        "\n".join(f"- {item}" for item in key_findings)
                        if key_findings else "- No key findings available."
                    )
                    + "\n\n**Identified Problems**\n"
                    + (
                        "\n".join(f"- {item}" for item in identified_problems)
                        if identified_problems else "- No problems identified."
                    )
                    + "\n\n**Trends and Patterns**\n"
                    + (
                        "\n".join(f"- {item}" for item in trends)
                        if trends else "- No trends identified."
                    )
                    + "\n\n**Recommendation**\nNo recommendation is available."
                    + f"\n\n**Reason**\n{reasoning}"
                )

                result = {
                    "final_response": final_response,
                    "recommendation": None,
                    "key_findings": key_findings,
                    "identified_problems": identified_problems,
                    "trends_and_patterns": trends,
                    "supporting_reasons": reasoning,
                }

                response_data = {
                    "task_id": state["task_id"],
                    "agent_name": "response_agent",
                    "status": "completed",
                    "result": result,
                    "error": None,
                }

            else:
                context = {
                    "plan": state.get("plan"),
                    "research_result": state.get("research_result"),
                    "analysis_result": state.get("analysis_result"),
                    "decision_result": decision,
                    "execution_result": state.get("execution_result"),
                    "agents_executed": state.get("agents_executed", []),
                    "approval_status": state.get("approval_status"),
                    "memory": (state.get("context") or {}).get("memory", {}),
                }

                result, response_data = self._run_agent_with_response(
                    self.deps.response_agent,
                    "response_agent",
                    state,
                    context,
                )
            if (
                isinstance(recommendation, str)
                and recommendation.strip()
                and recommendation.strip().casefold() != "no decision available"
            ):
                analysis = state.get("analysis_result") or {}
                key_findings = analysis.get("key_findings") or []
                identified_problems = (
                    analysis.get("identified_problems") or []
                )
                trends = analysis.get("trends_and_patterns") or []
                reasoning = decision.get("reasoning") or (
                    "The recommendation was selected by the Decision Agent."
                )

                final_response = (
                    f"**Analysis Summary**\n"
                    f"{analysis.get('analysis_summary') or 'The supplied data was analyzed.'}\n\n"
                    f"**Key Findings**\n"
                    + (
                        "\n".join(f"- {item}" for item in key_findings)
                        if key_findings else "- No key findings available."
                    )
                    + "\n\n**Identified Problems**\n"
                    + (
                        "\n".join(f"- {item}" for item in identified_problems)
                        if identified_problems else "- No problems identified."
                    )
                    + "\n\n**Trends and Patterns**\n"
                    + (
                        "\n".join(f"- {item}" for item in trends)
                        if trends else "- No trends identified."
                    )
                    + f"\n\n**Recommendation**\n{recommendation.strip()}"
                    + f"\n\n**Reason**\n{reasoning}"
                )

                result = {
                    "final_response": final_response,
                    "recommendation": recommendation.strip(),
                    "key_findings": key_findings,
                    "identified_problems": identified_problems,
                    "trends_and_patterns": trends,
                    "supporting_reasons": reasoning,
                }
            response_data["result"] = result
            executed, outputs = self._record_execution(
                state, "response_agent", response_data
            )

            return {
                "final_result": result,
                "current_agent": "response_agent",
                "next_agent": "save_memory",
                "agents_executed": executed,
                "agent_outputs": outputs,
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