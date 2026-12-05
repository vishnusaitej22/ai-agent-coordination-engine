
"""Persistent SQLite storage for short-term and shared memory."""

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _json_default(value: Any) -> str:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if hasattr(value, "dict"):
        return value.dict()
    if hasattr(value, "__dict__"):
        return vars(value)
    return str(value)


def to_json(value: Any) -> str:
    """Convert supported Python objects into JSON."""
    return json.dumps(value, default=_json_default, ensure_ascii=False)


def from_json(value: str) -> Any:
    """Decode JSON data."""
    return json.loads(value)


class SQLiteMemoryStore:
    """Store short-term messages and shared agent outputs."""

    def __init__(self, db_path: str | None = None) -> None:
        default_path = (
            Path(__file__).resolve().parents[1]
            / "data"
            / "memory.sqlite3"
        )
        self.db_path = Path(
            db_path or os.getenv("MEMORY_SQLITE_PATH", str(default_path))
        )
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            str(self.db_path),
            timeout=30,
        )
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS short_term_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    workflow_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_short_term_session
                ON short_term_messages(session_id, id)
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS shared_outputs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workflow_id TEXT NOT NULL,
                    agent_name TEXT NOT NULL,
                    response_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_shared_workflow
                ON shared_outputs(workflow_id, id)
                """
            )

    @staticmethod
    def _timestamp() -> str:
        return datetime.now(timezone.utc).isoformat()

    def save_short_term(
        self,
        session_id: str,
        workflow_id: str,
        role: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Save one conversation message."""
        if not session_id.strip():
            raise ValueError("session_id cannot be empty.")
        if not workflow_id.strip():
            raise ValueError("workflow_id cannot be empty.")
        if not role.strip():
            raise ValueError("role cannot be empty.")

        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO short_term_messages
                (session_id, workflow_id, role, content,
                 metadata_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    workflow_id,
                    role,
                    content,
                    to_json(metadata or {}),
                    self._timestamp(),
                ),
            )

    def get_short_term(
        self,
        session_id: str,
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        """Return the most recent messages in chronological order."""
        if limit < 1:
            raise ValueError("limit must be at least 1.")

        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT session_id, workflow_id, role, content,
                       metadata_json, created_at
                FROM short_term_messages
                WHERE session_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (session_id, limit),
            ).fetchall()

        messages = []
        for row in reversed(rows):
            messages.append(
                {
                    "session_id": row["session_id"],
                    "workflow_id": row["workflow_id"],
                    "role": row["role"],
                    "content": row["content"],
                    "metadata": from_json(row["metadata_json"]),
                    "created_at": row["created_at"],
                }
            )
        return messages

    def save_shared_output(
        self,
        workflow_id: str,
        agent_name: str,
        response: Any,
    ) -> None:
        """Save the complete response returned by an agent."""
        if not workflow_id.strip():
            raise ValueError("workflow_id cannot be empty.")
        if not agent_name.strip():
            raise ValueError("agent_name cannot be empty.")

        response_json = to_json(response)

        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO shared_outputs
                (workflow_id, agent_name, response_json, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    workflow_id,
                    agent_name,
                    response_json,
                    self._timestamp(),
                ),
            )

    def get_shared_context(
        self,
        workflow_id: str,
    ) -> dict[str, Any]:
        """Return the latest saved response for each agent."""
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT agent_name, response_json
                FROM shared_outputs
                WHERE workflow_id = ?
                ORDER BY id ASC
                """,
                (workflow_id,),
            ).fetchall()

        outputs: dict[str, Any] = {}
        for row in rows:
            outputs[row["agent_name"]] = from_json(
                row["response_json"]
            )

        return outputs
