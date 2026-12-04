# Workflow API Documentation

## 1. Overview

The API module exposes the AI Agent Coordination Engine workflow through FastAPI.

It provides endpoints to:
- Check API health.
- Submit a new workflow.
- Retrieve workflow status and results.
- Approve or reject workflows waiting for human approval.

## 2. Technology

- FastAPI
- Uvicorn
- Pydantic
- LangGraph

## 3. API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Check API health |
| POST | `/api/v1/workflows` | Create a workflow |
| GET | `/api/v1/workflows/{workflow_id}` | Retrieve workflow status |
| POST | `/api/v1/workflows/{workflow_id}/approval` | Submit an approval decision |

## 4. Run the API

From the project root, activate the virtual environment and run:

```powershell
uvicorn backend.api.main:app --reload
```

API documentation:

- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`
- Health check: `http://127.0.0.1:8000/health`

## 5. Create Workflow Example

POST `/api/v1/workflows`

```json
{
  "task_id": "task-001",
  "user_request": "Analyze the sales performance",
  "context": {},
  "max_retries": 2
}
```

## 6. Approval Example

POST `/api/v1/workflows/{workflow_id}/approval`

```json
{
  "decision": "approved",
  "comment": "Approved for execution"
}
```

Use `rejected` instead of `approved` to reject the request.

## 7. Error Handling

| HTTP Status | Meaning |
|---|---|
| 404 | Workflow not found |
| 409 | Workflow is not waiting for approval |
| 422 | Invalid request data |
| 500 | Workflow execution or approval processing error |

## 8. Current Limitations

- Workflow checkpoint storage currently uses LangGraph's in-memory checkpointer.
- Workflow state is not persistent across API server restarts.
- Full workflow execution depends on the integration and configuration of all required agent modules and services.
- Authentication and production deployment configuration are not yet implemented.