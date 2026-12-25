
"""Research Agent for the AI Agent Coordination Engine.

Collects and organizes evidence supplied through workflow context.
"""

import json
import re
from typing import Any

from pydantic import BaseModel

from backend.agents.base_agent import BaseAgent
from backend.core.llm_config import get_llm
from backend.tools.tool_registry import execute_tool
from M5.schemas import AgentInput, AgentResponse, AgentError


class ResearchAgent(BaseAgent):
    """Retrieves supplied evidence and organizes research findings."""

    METRIC_FIELDS = (
        "previous_sales",
        "current_sales",
        "customer_complaints",
        "customer_satisfaction",
    )

    def __init__(self, llm=None):
        super().__init__(
            agent_name="research_agent",
            input_schema=AgentInput,
            response_schema=AgentResponse,
            error_schema=AgentError,
            llm=llm if llm is not None else self._optional_llm(),
        )

    @staticmethod
    def _optional_llm():
        """Return no model only when an LLM provider is not configured."""
        try:
            return get_llm()
        except ValueError as exc:
            if "LLM provider is not configured" in str(exc):
                return None
            raise

    @classmethod
    def _extract_metrics(
        cls,
        documents: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Extract explicitly labelled business metrics from documents."""

        extracted = {}

        patterns = {
            "previous_sales": (
                r"previous\s+(?:(?:month(?:'s)?|monthly)\s+)?sales"
                r"\s*(?:were|was|are|is|of|:|=)?\s*(?:₹|rs\.?|inr)?\s*([\d,]+(?:\.\d+)?)"
            ),
            "current_sales": (
                r"current\s+(?:(?:month(?:'s)?|monthly)\s+)?sales"
                r"\s*(?:were|was|are|is|of|:|=)?\s*(?:₹|rs\.?|inr)?\s*([\d,]+(?:\.\d+)?)"
            ),
            "customer_complaints": (
                r"customer\s+complaints"
                r"\s*(?:were|was|of|:|=)?\s*([\d,]+)"
            ),
            "customer_satisfaction": (
                r"customer\s+satisfaction"
                r"\s*(?:was|of|:|=)?\s*([\d,]+(?:\.\d+)?)"
                r"\s*%?"
            ),
        }

        for document in documents:
            content = document.get("content", "")

            if not isinstance(content, str):
                continue

            for field, pattern in patterns.items():
                if field in extracted:
                    continue

                match = re.search(pattern, content, re.IGNORECASE)

                if match:
                    value = match.group(1).replace(",", "")
                    extracted[field] = float(value) if "." in value else int(value)

        return extracted

    @staticmethod
    def _extract_json(text: str) -> dict[str, Any]:
        """Extract a JSON object from the LLM response."""

        if not isinstance(text, str) or not text.strip():
            raise ValueError("The LLM returned an empty research response.")

        cleaned = text.strip()
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)

        start = cleaned.find("{")
        end = cleaned.rfind("}")

        if start == -1 or end <= start:
            raise ValueError("The LLM did not return a valid JSON object.")

        result = json.loads(cleaned[start:end + 1])

        if not isinstance(result, dict):
            raise ValueError("Research output must be a JSON object.")

        required = {"findings", "evidence_summary", "limitations"}

        if not required.issubset(result):
            raise ValueError(
                f"Research output is missing fields: {sorted(required - result.keys())}"
            )

        for field in required:
            if not isinstance(result[field], list):
                raise ValueError(f"'{field}' must be a list.")

            if not all(
                isinstance(item, str) and item.strip()
                for item in result[field]
            ):
                raise ValueError(f"Every item in '{field}' must be a non-empty string.")

        return {
            "findings": result["findings"],
            "evidence_summary": result["evidence_summary"],
            "limitations": result["limitations"],
        }

    @staticmethod
    def _get_documents(context: dict[str, Any]) -> list[dict[str, Any]]:
        """Get research documents supplied by the workflow."""

        documents = context.get("research_documents")

        if documents is None:
            documents = context.get("documents")

        if documents is None:
            documents = context.get("research_data")

        if isinstance(documents, dict):
            # A metrics dictionary is data, not a list of documents.
            return []

        if documents is None:
            return []

        if not isinstance(documents, list):
            raise TypeError("Research documents must be supplied as a list.")

        if not all(isinstance(item, dict) for item in documents):
            raise TypeError("Every research document must be a dictionary.")

        return documents

    def _retrieve_evidence(
        self,
        questions: list[str],
        documents: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Search supplied documents using the M3 Search Tool."""

        if not documents:
            return []

        retrieved = []
        seen = set()

        for question in questions:
            result = execute_tool(
                "search_information",
                query=question,
                documents=documents,
            )

            for document in result.get("results", []):
                key = json.dumps(document, sort_keys=True, default=str)

                if key not in seen:
                    seen.add(key)
                    retrieved.append(document)

        return retrieved

    def _build_prompt(
        self,
        user_request: str,
        plan: dict[str, Any],
        evidence: list[dict[str, Any]],
    ) -> str:
        """Build an evidence-grounded research prompt."""

        research_input = {
            "user_request": user_request,
            "research_questions": plan.get("research_questions", []),
            "required_evidence": plan.get("required_evidence", []),
            "retrieved_documents": evidence,
        }

        return f"""
You are the Research Agent in an AI Agent Coordination Engine.

Organize the supplied evidence to answer the research questions.

RESEARCH INPUT:
{json.dumps(research_input, indent=2, ensure_ascii=False, default=str)}

STRICT RULES:
1. Use only the supplied retrieved documents.
2. Never invent facts, figures, statistics, sources, or quotations.
3. Do not treat a research question as evidence.
4. If evidence is unavailable, explicitly state that it is unavailable.
5. Distinguish documented facts from interpretations.
6. Do not create business metrics that are absent from the evidence.
7. Keep findings concise and relevant.
8. Do not make recommendations or perform business analysis.
9. Do not claim to have searched the live internet.
10. Return empty lists when no findings can be supported.

Return ONLY valid JSON with exactly these fields:
{{
  "findings": ["Evidence-supported finding"],
  "evidence_summary": ["Summary of supplied evidence"],
  "limitations": ["Missing evidence or research limitation"]
}}
""".strip()
    def execute(
        self,
        input_data: BaseModel | dict[str, Any],
    ) -> BaseModel:
        """Execute research and return a standard AgentResponse."""

        validated_input = self.validate_input(input_data)

        try:
            context = validated_input.context or {}
            plan = context.get("plan") or {}

            if not isinstance(plan, dict):
                raise TypeError("Research plan must be a dictionary.")

            questions = plan.get("research_questions", [])
            if not isinstance(questions, list):
                raise TypeError("Research questions must be a list.")

            documents = self._get_documents(context)
            evidence = self._retrieve_evidence(questions, documents)

            # Use the LLM when available; otherwise preserve supplied evidence.
            if evidence and self.llm is not None:
                prompt = self._build_prompt(
                    user_request=validated_input.user_request,
                    plan=plan,
                    evidence=evidence,
                )

                llm_result = self.invoke_llm(prompt)
                content = getattr(llm_result, "content", llm_result)

                if isinstance(content, list):
                    content = "\n".join(
                        block.get("text", "")
                        for block in content
                        if isinstance(block, dict)
                    )

                research = self._extract_json(content)

            elif evidence:
                findings = [
                    document["content"].strip()
                    for document in evidence
                    if isinstance(document.get("content"), str)
                    and document["content"].strip()
                ]

                research = {
                    "findings": findings,
                    "evidence_summary": [
                        f"Retrieved {len(evidence)} document(s) from supplied workflow context."
                    ],
                    "limitations": [
                        "LLM summarization is unavailable; findings are presented as supplied evidence without synthesis."
                    ],
                }

            else:
                research = {
                    "findings": [],
                    "evidence_summary": [],
                    "limitations": [
                        "No matching evidence was retrieved from supplied documents."
                    ],
                }

            # Preserve only business metrics actually supplied.
            supplied_data = context.get("research_data")

            if not isinstance(supplied_data, dict):
                supplied_data = {}

            research_data = self._extract_metrics(
                evidence + [{"content": validated_input.user_request}]
            )

            # Explicitly supplied metrics take priority over extracted values.
            research_data.update({
                field: supplied_data[field]
                for field in self.METRIC_FIELDS
                if field in supplied_data
            })

            missing_metrics = [
                field
                for field in self.METRIC_FIELDS
                if field not in research_data
            ]

            limitations = list(research["limitations"])

            if not evidence and research_data:
                limitations = [
                    "No external research documents were supplied; business metrics were extracted directly from the user request."
                ]

            if missing_metrics:
                limitations.append(
                    "Business metrics not supplied: "
                    + ", ".join(missing_metrics)
                )

            result = {
                **research_data,
                "research_data": research_data,
                "findings": research["findings"],
                "evidence_summary": research["evidence_summary"],
                "limitations": limitations,
                "sources": evidence,
                "missing_metrics": missing_metrics,
                "evidence_count": len(evidence),
            }

            return self.create_success_response(
                task_id=validated_input.task_id,
                result=result,
                next_agent="analysis_agent",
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
                error_code="RESEARCH_FAILED",
                message="The Research Agent could not complete the research task.",
                details=str(exc),
            )
