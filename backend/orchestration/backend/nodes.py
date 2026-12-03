"""LangGraph node implementations, dependency protocols, and safe mock fallbacks."""

from __future__ import annotations

import importlib
import logging
from dataclasses import dataclass, field
from typing import Any, Optional, Protocol, runtime_checkable

from backend.api.schemas.agent_schema import AgentError, AgentInput, AgentResponse, AgentStatus
from backend.orchestration.state import WorkflowState

logger = logging.getLogger(__name__)


@runtime_checkable
class AgentProtocol(Protocol):
    """Common interface agreed across M1, M2, M4, M5, and M7."""

    def execute(self, input_data: AgentInput | dict[str, Any]) -> AgentResponse | dict[str, Any]:
        """Execute the agent task and return a structured AgentResponse."""


@runtime_checkable
class MemoryManagerProtocol(Protocol):
    """Expected M6 memory integration interface."""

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
