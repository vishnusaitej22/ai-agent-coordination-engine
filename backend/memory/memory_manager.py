
"""Main interface for the M6 Memory Management module."""

from typing import Any

from backend.memory.long_term import LongTermMemory
from backend.memory.storage import SQLiteMemoryStore


class MemoryManager:
    """Coordinate short-term, shared, and long-term memory."""

    def __init__(self) -> None:
        """Initialize memory stores using their default settings."""
        self.short_term_store = SQLiteMemoryStore()
        self.long_term_store = LongTermMemory()

    def load_context(
        self,
        workflow_id: str,
        session_id: str | None,
        query: str,
        top_k: int = 5,
    ) -> dict[str, Any]:
        """Load all relevant memory for a workflow."""
        short_term_history = (
            self.get_short_term(session_id=session_id, limit=10)
            if session_id
            else []
        )

        return {
            "short_term_history": short_term_history,
            "shared_context": self.get_shared_context(workflow_id),
            "long_term_matches": self.retrieve_long_term(
                query=query,
                top_k=top_k,
            ),
        }

    def save_short_term(
        self,
        session_id: str,
        workflow_id: str,
        role: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Save a user or assistant conversation message."""
        self.short_term_store.save_short_term(
            session_id=session_id,
            workflow_id=workflow_id,
            role=role,
            content=content,
            metadata=metadata,
        )

    def get_short_term(
        self,
        session_id: str,
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        """Retrieve recent conversation history."""
        return self.short_term_store.get_short_term(
            session_id=session_id,
            limit=limit,
        )

    def save_shared_output(
        self,
        workflow_id: str,
        agent_name: str,
        response: Any,
    ) -> None:
        """Save a complete agent response for downstream agents."""
        self.short_term_store.save_shared_output(
            workflow_id=workflow_id,
            agent_name=agent_name,
            response=response,
        )

    def get_shared_context(
        self,
        workflow_id: str,
    ) -> dict[str, Any]:
        """Retrieve outputs produced by agents in a workflow."""
        return self.short_term_store.get_shared_context(
            workflow_id=workflow_id,
        )

    def save_workflow_summary(
        self,
        workflow_id: str,
        user_request: str,
        final_result: Any,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Save the completed workflow to long-term memory."""
        self.long_term_store.save_workflow_summary(
            workflow_id=workflow_id,
            user_request=user_request,
            final_result=final_result,
            metadata=metadata,
        )

    def retrieve_long_term(
        self,
        query: str,
        top_k: int = 5,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Search long-term workflow memory."""
        return self.long_term_store.retrieve_long_term(
            query=query,
            top_k=top_k,
            filters=filters,
        )
