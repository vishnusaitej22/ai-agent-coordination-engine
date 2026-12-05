
"""ChromaDB storage for long-term workflow memory."""

import os
from pathlib import Path
from typing import Any

import chromadb

from backend.memory.storage import to_json


class LongTermMemory:
    """Save and retrieve long-term workflow summaries."""

    def __init__(self) -> None:
        default_path = (
            Path(__file__).resolve().parents[1]
            / "data"
            / "chroma"
        )
        persist_path = Path(
            os.getenv(
                "CHROMA_PERSIST_DIRECTORY",
                str(default_path),
            )
        )
        persist_path.mkdir(parents=True, exist_ok=True)

        self.client = chromadb.PersistentClient(
            path=str(persist_path)
        )
        self.collection = self.client.get_or_create_collection(
            name=os.getenv(
                "CHROMA_COLLECTION_NAME",
                "workflow_summaries",
            )
        )

    def save_workflow_summary(
        self,
        workflow_id: str,
        user_request: str,
        final_result: Any,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Persist a workflow summary for semantic retrieval."""
        if not workflow_id.strip():
            raise ValueError("workflow_id cannot be empty.")

        result_json = to_json(final_result)
        document = (
            f"User request: {user_request}\n"
            f"Final workflow result: {result_json}"
        )

        safe_metadata: dict[str, str | int | float | bool] = {
            "workflow_id": workflow_id,
            "user_request": user_request,
            "metadata_json": to_json(metadata or {}),
        }

        self.collection.upsert(
            ids=[workflow_id],
            documents=[document],
            metadatas=[safe_metadata],
        )

    def retrieve_long_term(
        self,
        query: str,
        top_k: int = 5,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Retrieve semantically similar workflow summaries."""
        if top_k < 1:
            raise ValueError("top_k must be at least 1.")

        if not query.strip() or self.collection.count() == 0:
            return []

        arguments: dict[str, Any] = {
            "query_texts": [query],
            "n_results": min(top_k, self.collection.count()),
            "include": [
                "documents",
                "metadatas",
                "distances",
            ],
        }

        if filters:
            arguments["where"] = filters

        results = self.collection.query(**arguments)

        ids = results.get("ids", [[]])[0]
        documents = results.get("documents", [[]])[0]
        metadatas = results.get("metadatas", [[]])[0]
        distances = results.get("distances", [[]])[0]

        matches = []
        for index, memory_id in enumerate(ids):
            matches.append(
                {
                    "id": memory_id,
                    "document": documents[index],
                    "metadata": metadatas[index] or {},
                    "distance": (
                        distances[index]
                        if distances
                        else None
                    ),
                }
            )

        return matches
