            application.state.workflow_manager = workflow_manager or WorkflowManager()
        yield

    api_prefix = os.getenv("API_V1_PREFIX", "/api/v1")
    cors_origins_raw = os.getenv("CORS_ORIGINS", "http://localhost:5173")
    cors_origins = [origin.strip() for origin in cors_origins_raw.split(",") if origin.strip()]

    application = FastAPI(
        title="AI Agent Coordination & Decision Engine API",
        version="1.0.0",
        description="M7 LangGraph Orchestration, Workflow Automation, and Backend API.",
        lifespan=lifespan,
    )

    application.state.workflow_manager = workflow_manager

    application.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.get("/health", tags=["health"])
    @application.get(f"{api_prefix}/health", tags=["health"])
    def health_check() -> dict[str, str]:
        """Liveness check endpoint."""
        return {"status": "ok", "service": "ai-agent-coordination-engine"}

    application.include_router(workflow_router, prefix=api_prefix)
    application.include_router(agent_router, prefix=api_prefix)
    application.include_router(memory_router, prefix=api_prefix)

    return application


app = create_app()
