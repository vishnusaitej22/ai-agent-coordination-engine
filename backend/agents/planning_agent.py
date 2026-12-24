
"""Planning Agent for the AI Agent Coordination Engine.

Creates structured, evidence-focused plans from user requests.
"""

import json
import re
from typing import Any

from pydantic import BaseModel, ValidationError

from backend.agents.base_agent import BaseAgent
from M5.schemas import AgentInput, AgentResponse, AgentError
from backend.core.llm_config import get_llm


class PlanningAgent(BaseAgent):
    """Creates a structured workflow plan using the configured LLM."""

    def __init__(self, llm=None):
        super().__init__(
            agent_name="planning_agent",
            input_schema=AgentInput,
            response_schema=AgentResponse,
            error_schema=AgentError,
            llm=llm if llm is not None else get_llm(),
        )

    @staticmethod
    def _extract_json(text: str) -> dict[str, Any]:
        """Extract and validate a JSON object from LLM output."""

        if not isinstance(text, str) or not text.strip():
            raise ValueError("The LLM returned an empty response.")

        cleaned = text.strip()

        # Remove optional Markdown JSON fences.
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)

        start = cleaned.find("{")
        end = cleaned.rfind("}")

        if start == -1 or end <= start:
            raise ValueError("The LLM did not return a JSON object.")

        result = json.loads(cleaned[start:end + 1])

        if not isinstance(result, dict):
            raise ValueError("The generated plan must be a JSON object.")

        required_fields = {
            "objective",
            "tasks",
            "research_questions",
            "required_evidence",
            "success_criteria",
        }

        missing = required_fields - result.keys()

        if missing:
            raise ValueError(
                f"The generated plan is missing fields: {sorted(missing)}"
            )

        if not isinstance(result["objective"], str) or not result["objective"].strip():
            raise ValueError("Plan objective must be a non-empty string.")

        for field in required_fields - {"objective"}:
            value = result[field]

            if not isinstance(value, list) or not value:
                raise ValueError(
                    f"Plan field '{field}' must be a non-empty list."
                )

            if not all(isinstance(item, str) and item.strip() for item in value):
                raise ValueError(
                    f"Every item in '{field}' must be a non-empty string."
                )

        return {
            "objective": result["objective"].strip(),
            "tasks": result["tasks"],
            "research_questions": result["research_questions"],
            "required_evidence": result["required_evidence"],
            "success_criteria": result["success_criteria"],
        }

    def _build_prompt(
        self,
        user_request: str,
        context: dict[str, Any],
    ) -> str:
        """Build an evidence-focused planning prompt."""

        context_json = json.dumps(
            context,
            indent=2,
            ensure_ascii=False,
            default=str,
        )

        return f"""
You are the Planning Agent in an AI Agent Coordination Engine.

Create a clear, practical plan for the user's request.

USER REQUEST:
{user_request}

AVAILABLE CONTEXT:
{context_json}

RULES:
1. Understand the user's exact request.
2. Generate at least 3 distinct tasks. Each task must describe a different action.
3. For example, for a request about AI benefits:
   - Identify the first AI benefit and explain its use.
   - Identify the second AI benefit and explain its use.
   - Identify the third AI benefit and suggest implementation steps.
4. Generate at least 2 relevant research questions.
5. List specific evidence or information needed by the Research Agent.
6. Never use "N/A" when relevant information can be identified.
7. Do not invent facts, statistics, datasets, or research findings.
8. Separate research activities from reasoning and recommendations.
9. If information is missing, identify what needs to be collected.
10. Keep the plan relevant, realistic, and concise.
11. Do not execute tools or call other agents.

Return ONLY one valid JSON object with exactly these fields:
{{
  "objective": "A concise statement of the user's objective",
  "tasks": ["Step 1", "Step 2", "Step 3"],
  "research_questions": ["Question 1", "Question 2"],
  "required_evidence": ["Specific evidence needed"],
  "success_criteria": ["Criterion 1", "Criterion 2"]
}}
""".strip()

    def execute(
        self,
        input_data: BaseModel | dict[str, Any],
    ) -> BaseModel:
        """Execute planning and return a standard AgentResponse."""

        validated_input = self.validate_input(input_data)

        try:
            prompt = self._build_prompt(
                user_request=validated_input.user_request,
                context=validated_input.context,
            )

            llm_result = self.invoke_llm(prompt)
            content = getattr(llm_result, "content", llm_result)

            if isinstance(content, list):
                content = "\n".join(
                    block.get("text", "")
                    for block in content
                    if isinstance(block, dict)
                )

            plan = self._extract_json(content)

            return self.create_success_response(
                task_id=validated_input.task_id,
                result=plan,
                next_agent="research_agent",
                status="completed",
            )

        except Exception as exc:
            self.log_failure(
                task_id=validated_input.task_id,
                message=str(exc),
                exc_info=True,
            )

            return self.create_error_response(
                task_id=validated_input.task_id,
                error_code="PLANNING_FAILED",
                message="The Planning Agent could not create a valid plan.",
                details=str(exc),
            )
