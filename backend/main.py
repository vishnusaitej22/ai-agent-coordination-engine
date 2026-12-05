"""Root backend FastAPI entrypoint re-exporting app from backend.api.main."""

from backend.api.main import app, create_app, workflow_service

__all__ = ["app", "create_app", "workflow_service"]
