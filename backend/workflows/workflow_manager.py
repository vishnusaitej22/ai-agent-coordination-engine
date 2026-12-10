"""Database-backed workflow manager complementing WorkflowService."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
from typing import Any, Optional

from sqlalchemy import desc, func, select

from backend.api.schemas import (
    AgentInfo,
    WorkflowDetailResponse,
    WorkflowResponse,
)
from backend.database.connection import init_db, session_scope
from backend.database.models import (
    AgentExecutionModel,
    ApprovalRequestModel,
    ToolExecutionModel,
    WorkflowModel,
    WorkflowTaskModel,
)

logger = logging.getLogger(__name__)

AGENT_CATALOG: dict[str, tuple[str, str]] = {
    "planning_agent": ("Planning Agent", "Decomposes business requests into structured task plans."),
    "research_agent": ("Research Agent", "Collects supporting evidence from tools and data sources."),
    "analysis_agent": ("Analysis Agent", "Identifies trends, comparisons, and analytical findings."),
    "decision_agent": ("Decision Agent", "Evaluates options and recommends preferred actions."),
    "response_agent": ("Response Agent", "Formats the final grounded response for the user."),
}


class WorkflowManager:
    """Persists workflow snapshots, agent logs, tool calls, and approval records."""

    def __init__(self, persist_to_db: bool = True) -> None:
        self.persist_to_db = persist_to_db
        if self.persist_to_db:
            try:
                init_db()
            except Exception as exc:
                logger.warning("Database initialization skipped: %s", exc)
                self.persist_to_db = False

    def sync_state(
        self,
        workflow_id: str,
        state: dict[str, Any],
        workflow_type: str = "business_analysis",
    ) -> None:
        """Create or update database records from a LangGraph workflow state."""
        if not self.persist_to_db:
            return

        with session_scope() as db:
            record = db.get(WorkflowModel, workflow_id)
            if record is None:
                record = WorkflowModel(
                    id=workflow_id,
                    task_id=str(state.get("task_id") or workflow_id),
                    session_id=state.get("session_id"),
                    workflow_type=workflow_type,
                    user_request=str(state.get("user_request") or ""),
                    context=dict(state.get("context") or {}),
                )
                db.add(record)

            record.status = str(state.get("status") or "pending")
            record.current_agent = state.get("current_agent")
            record.agents_executed = list(state.get("agents_executed") or [])
            record.plan = state.get("plan")
            record.research_result = state.get("research_result")
            record.analysis_result = state.get("analysis_result")
            record.decision_result = state.get("decision_result")
            record.agent_outputs = dict(state.get("agent_outputs") or {})
            record.execution_result = state.get("execution_result")
            record.final_result = state.get("final_result")
            record.error = state.get("error")
            record.retry_count = int(state.get("retry_count") or 0)
            record.approval_status = str(state.get("approval_status") or "not_required")

            if record.plan and not record.tasks:
                for idx, step in enumerate(record.plan.get("steps", []), start=1):
                    if isinstance(step, dict):
                        db.add(
                            WorkflowTaskModel(
                                workflow_id=workflow_id,
                                step_order=int(step.get("step", idx)),
                                title=str(step.get("title", f"Step {idx}"))[:255],
                                assigned_agent=step.get("agent"),
                                status="completed",
                                payload=step,
                            )
                        )

            recorded_agents = {row.agent_name for row in record.agent_executions}
            for agent_name, payload in (record.agent_outputs or {}).items():
                if agent_name not in recorded_agents and isinstance(payload, dict):
                    db.add(
                        AgentExecutionModel(
                            workflow_id=workflow_id,
                            task_id=record.task_id,
                            agent_name=agent_name,
                            status=str(payload.get("status", "completed")),
                            attempt=1 + int((state.get("retry_attempts") or {}).get(agent_name, 0)),
                            input_payload={"task_id": record.task_id, "user_request": record.user_request},
                            output_payload=payload,
                            error=payload.get("error"),
                        )
                    )

            exec_res = state.get("execution_result")
            if isinstance(exec_res, dict) and exec_res.get("tool") and not record.tool_executions:
                db.add(
                    ToolExecutionModel(
                        workflow_id=workflow_id,
                        tool_name=str(exec_res["tool"]),
                        status=str(exec_res.get("status", "completed")),
                        input_payload={},
                        output_payload=exec_res,
                        error=exec_res.get("error"),
                    )
                )

            if record.status == "waiting_for_approval":
                has_pending = any(req.status == "pending" for req in record.approval_requests)
                if not has_pending:
                    db.add(
                        ApprovalRequestModel(
                            workflow_id=workflow_id,
                            action_type="execution_tool",
                            action_payload=(record.context or {}).get("execution_tool") or {},
                            status="pending",
                        )
                    )

    def resolve_approval_record(
        self,
        workflow_id: str,
        decision: str,
        approver: str = "operator",
        comment: Optional[str] = None,
    ) -> None:
        """Mark pending approval record as approved or rejected."""
        if not self.persist_to_db:
            return

        with session_scope() as db:
            req = db.scalar(
                select(ApprovalRequestModel)
                .where(
                    ApprovalRequestModel.workflow_id == workflow_id,
                    ApprovalRequestModel.status == "pending",
                )
                .order_by(desc(ApprovalRequestModel.created_at))
            )
            if req is not None:
                req.status = decision
                req.approver = approver
                req.comment = comment
                req.resolved_at = datetime.now(timezone.utc)

    def mark_cancelled(self, workflow_id: str) -> Optional[WorkflowDetailResponse]:
        """Update persisted workflow status to skipped/cancelled."""
        if not self.persist_to_db:
            return None

        with session_scope() as db:
            record = db.get(WorkflowModel, workflow_id)
            if record is None:
                return None
            record.status = "skipped"
            record.error = {
                "code": "WORKFLOW_CANCELLED",
                "message": "Workflow cancelled by user request.",
                "agent_name": record.current_agent,
            }
            db.flush()
            return self.to_detail_response(record)

    def list_workflows(
        self,
        status: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[WorkflowDetailResponse], int]:
        """List persisted workflows newest first."""
        if not self.persist_to_db:
            return [], 0

        with session_scope() as db:
            query = select(WorkflowModel)
            count_query = select(func.count()).select_from(WorkflowModel)
            if status:
                query = query.where(WorkflowModel.status == status)
                count_query = count_query.where(WorkflowModel.status == status)

            total = db.scalar(count_query) or 0
            rows = list(
                db.scalars(
                    query.order_by(desc(WorkflowModel.created_at)).offset(offset).limit(limit)
                ).all()
            )
            return [self.to_detail_response(r) for r in rows], total

    def get_workflow_detail(self, workflow_id: str) -> Optional[WorkflowDetailResponse]:
        """Fetch a persisted workflow detail record."""
        if not self.persist_to_db:
            return None

        with session_scope() as db:
            record = db.get(WorkflowModel, workflow_id)
            return self.to_detail_response(record) if record is not None else None

    def get_agent_catalog(self, agents_map: Optional[dict[str, Any]] = None) -> list[AgentInfo]:
        """Return registered agent metadata plus latest execution status."""
        latest_by_agent: dict[str, AgentExecutionModel] = {}
        if self.persist_to_db:
            with session_scope() as db:
                for agent_name in AGENT_CATALOG:
                    row = db.scalar(
                        select(AgentExecutionModel)
                        .where(AgentExecutionModel.agent_name == agent_name)
                        .order_by(desc(AgentExecutionModel.created_at))
                    )
                    if row is not None:
                        latest_by_agent[agent_name] = row

        catalog: list[AgentInfo] = []
        for name, (role, desc_text) in AGENT_CATALOG.items():
            agent_obj = (agents_map or {}).get(name)
            row = latest_by_agent.get(name)
            catalog.append(
                AgentInfo(
                    name=name,
                    role=role,
                    description=desc_text,
                    is_mock=bool(getattr(agent_obj, "is_mock", False)),
                    status=row.status if row else "ready",
                    last_executed_at=row.created_at if row else None,
                )
            )
        return catalog

    def get_agent_status(self, agent_name: str, agents_map: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        """Return recent execution statistics for a specific agent."""
        role, desc_text = AGENT_CATALOG[agent_name]
        agent_obj = (agents_map or {}).get(agent_name)
        recent: list[dict[str, Any]] = []
        if self.persist_to_db:
            with session_scope() as db:
                rows = list(
                    db.scalars(
                        select(AgentExecutionModel)
                        .where(AgentExecutionModel.agent_name == agent_name)
                        .order_by(desc(AgentExecutionModel.created_at))
                        .limit(20)
                    ).all()
                )
                recent = [
                    {
                        "workflow_id": row.workflow_id,
                        "task_id": row.task_id,
                        "status": row.status,
                        "attempt": row.attempt,
                        "error": row.error,
                        "created_at": row.created_at,
                    }
                    for row in rows
                ]
        return {
            "name": agent_name,
            "role": role,
            "description": desc_text,
            "is_mock": bool(getattr(agent_obj, "is_mock", False)),
            "total_recent": len(recent),
            "recent_executions": recent,
        }

    @staticmethod
    def to_detail_response(record: WorkflowModel) -> WorkflowDetailResponse:
        """Map WorkflowModel ORM instance to WorkflowDetailResponse."""
        return WorkflowDetailResponse(
            workflow_id=record.id,
            task_id=record.task_id,
            workflow_type=record.workflow_type,
            user_request=record.user_request,
            context=dict(record.context or {}),
            status=record.status,  # type: ignore[arg-type]
            current_agent=record.current_agent,
            agents_executed=list(record.agents_executed or []),
            plan=record.plan,
            research_result=record.research_result,
            analysis_result=record.analysis_result,
            decision_result=record.decision_result,
            execution_result=record.execution_result,
            agent_outputs=dict(record.agent_outputs or {}),
            final_result=record.final_result,
            error=record.error,
            retry_count=record.retry_count,
            approval_status=record.approval_status,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )

    @staticmethod
    def to_response(record: WorkflowModel) -> WorkflowResponse:
        """Map WorkflowModel ORM instance to Contract E WorkflowResponse."""
        return WorkflowResponse(
            workflow_id=record.id,
            status=record.status,  # type: ignore[arg-type]
            agents_executed=list(record.agents_executed or []),
            final_result=record.final_result,
            error=record.error,
            approval_status=record.approval_status,
        )
