# Backend Deployment & Local Docker Guide (M7)

This guide covers running the M7 FastAPI + LangGraph backend locally with PostgreSQL, Alembic migrations, and Docker Compose (coordinating with M8 for frontend and AWS deployment).

## 1. Local Development (SQLite or PostgreSQL)

From `backend/`:

```bash
python -m venv .venv
# Windows: .\.venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
pytest -v
uvicorn backend.main:app --reload --port 8000
```

## 2. Database Migrations (Alembic + PostgreSQL)

Set `DATABASE_URL` in `.env` (for example `postgresql+psycopg://postgres:postgres@localhost:5432/ai_agent_engine`), then from `backend/`:

```bash
alembic upgrade head
```

## 3. Docker Compose (PostgreSQL + Backend API)

From the repository root:

```bash
docker compose up -d --build
docker compose exec backend alembic -c /app/backend/alembic.ini upgrade head
```

- FastAPI docs: `http://localhost:8000/docs`
- Health check: `http://localhost:8000/api/v1/health`

## 4. Production Notes for AWS (M7 + M8)

- Set `LANGGRAPH_CHECKPOINTER=postgres` (after installing `langgraph-checkpoint-postgres`) to persist interrupted human-approval checkpoints across container restarts.
- Restrict `CORS_ORIGINS` to the deployed M8 frontend URL.
- Never commit `.env`, API keys, or database credentials.
