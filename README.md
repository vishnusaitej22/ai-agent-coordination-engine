# AI Agent Coordination & Decision Engine

An AI-powered multi-agent system that coordinates specialized agents to analyze business problems, conduct research, evaluate decisions, and generate actionable recommendations.

## Live Demo

- **Frontend:** https://ai-agent-coordination-engine.pages.dev
- **Backend API:** https://ai-agent-coordination-engine.onrender.com
- **API Documentation:** https://ai-agent-coordination-engine.onrender.com/docs

## Project Overview

The AI Agent Coordination Engine uses a multi-agent architecture to automate complex business workflows.

It coordinates five specialized agents:

1. **Planning Agent** – Breaks user requests into structured tasks.
2. **Research Agent** – Collects and extracts relevant information and metrics.
3. **Analysis Agent** – Identifies business problems, trends, and key findings.
4. **Decision Agent** – Evaluates available options and generates recommendations.
5. **Response Agent** – Produces a structured final response.

## Key Features

- Multi-agent workflow orchestration
- Business analysis and decision support
- Workflow creation and execution
- Workflow history and monitoring
- JWT-based user authentication
- Protected API endpoints
- Memory integration
- React-based dashboard
- REST API with interactive Swagger documentation
- Optional local LLM integration using Ollama

## Technology Stack

**Backend**
- Python
- FastAPI
- LangChain
- LangGraph
- SQLAlchemy
- JWT Authentication

**Frontend**
- React
- Vite
- JavaScript
- CSS

**Deployment**
- Render – Backend hosting
- Cloudflare Pages – Frontend hosting
- GitHub – Source code management

## Architecture

User Request → Planning Agent → Research Agent → Analysis Agent → Decision Agent → Response Agent → Final Result

## Example Use Case

Analyze a decline in monthly sales using:

- Previous sales: 50,000
- Current sales: 42,000
- Customer complaints: 18
- Customer satisfaction: 76%

The system identifies an 8,000 decrease in sales (16%) and generates findings and qualitative improvement suggestions.

## Testing

Backend test suite:

```bash
pytest backend/tests -q -p no:cacheprovider
```

Latest verified result: **83 tests passed**, with one dependency deprecation warning.

## Running Locally

### Backend

```bash
pip install -r backend/requirements.txt
python -m uvicorn backend.api.main:app --reload --host 127.0.0.1 --port 8000
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

## Authentication

The application supports:

- User registration
- User login
- JWT-based authentication
- Protected workflow and agent endpoints
- Logout

## Repository

GitHub: https://github.com/vishnusaitej22/ai-agent-coordination-engine

Branch: `feature/m7-orchestration-completion`

## Project Status

Core multi-agent orchestration, analysis, decision-making, authentication, frontend integration, and deployment are implemented.

The application is deployed and has been tested using its live frontend and backend APIs.