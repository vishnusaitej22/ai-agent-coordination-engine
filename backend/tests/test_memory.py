
"""Unit tests for the M6 Memory Management module."""

from backend.memory.memory_manager import MemoryManager


class FakeLongTermMemory:
    """Mock long-term storage for isolated unit tests."""

    def __init__(self):
        self.summaries = {}

    def save_workflow_summary(
        self,
        workflow_id,
        user_request,
        final_result,
        metadata=None,
    ):
        self.summaries[workflow_id] = {
            "workflow_id": workflow_id,
            "user_request": user_request,
            "final_result": final_result,
            "metadata": metadata or {},
        }

    def retrieve_long_term(
        self,
        query,
        top_k=5,
        filters=None,
    ):
        return [
            {
                "id": workflow_id,
                "document": item["user_request"],
                "metadata": item["metadata"],
                "distance": 0.1,
            }
            for workflow_id, item in list(self.summaries.items())[:top_k]
            if query.lower() in item["user_request"].lower()
        ]


def create_manager(tmp_path, monkeypatch):
    """Create a manager with temporary SQLite and mocked ChromaDB."""
    monkeypatch.setenv(
        "MEMORY_SQLITE_PATH",
        str(tmp_path / "test_memory.sqlite3"),
    )

    monkeypatch.setattr(
        "backend.memory.memory_manager.LongTermMemory",
        FakeLongTermMemory,
    )

    return MemoryManager()


def test_short_term_memory(tmp_path, monkeypatch):
    manager = create_manager(tmp_path, monkeypatch)

    manager.save_short_term(
        session_id="session-1",
        workflow_id="workflow-1",
        role="user",
        content="Prepare a sales analysis.",
        metadata={"source": "test"},
    )

    manager.save_short_term(
        session_id="session-1",
        workflow_id="workflow-1",
        role="assistant",
        content="I will prepare the analysis.",
    )

    messages = manager.get_short_term("session-1", limit=10)

    assert len(messages) == 2
    assert messages[0]["role"] == "user"
    assert messages[1]["role"] == "assistant"
    assert messages[0]["metadata"]["source"] == "test"


def test_shared_agent_memory(tmp_path, monkeypatch):
    manager = create_manager(tmp_path, monkeypatch)

    response = {
        "task_id": "task-1",
        "agent_name": "planning_agent",
        "status": "completed",
        "result": {
            "steps": ["Research", "Analyze", "Decide"]
        },
    }

    manager.save_shared_output(
        workflow_id="workflow-1",
        agent_name="planning_agent",
        response=response,
    )

    shared = manager.get_shared_context("workflow-1")

    assert "planning_agent" in shared
    assert shared["planning_agent"]["task_id"] == "task-1"
    assert shared["planning_agent"]["result"]["steps"] == [
        "Research",
        "Analyze",
        "Decide",
    ]


def test_long_term_memory(tmp_path, monkeypatch):
    manager = create_manager(tmp_path, monkeypatch)

    manager.save_workflow_summary(
        workflow_id="workflow-1",
        user_request="Analyze monthly sales.",
        final_result={"summary": "Sales increased."},
        metadata={"task_id": "task-1"},
    )

    results = manager.retrieve_long_term(
        query="monthly sales",
        top_k=5,
    )

    assert len(results) == 1
    assert results[0]["id"] == "workflow-1"


def test_load_context(tmp_path, monkeypatch):
    manager = create_manager(tmp_path, monkeypatch)

    manager.save_short_term(
        session_id="session-1",
        workflow_id="workflow-1",
        role="user",
        content="Review customer feedback.",
    )

    manager.save_shared_output(
        workflow_id="workflow-1",
        agent_name="research_agent",
        response={"status": "completed", "result": "Feedback collected"},
    )

    context = manager.load_context(
        workflow_id="workflow-1",
        session_id="session-1",
        query="customer feedback",
        top_k=5,
    )

    assert "short_term_history" in context
    assert "shared_context" in context
    assert "long_term_matches" in context

    assert len(context["short_term_history"]) == 1
    assert "research_agent" in context["shared_context"]
