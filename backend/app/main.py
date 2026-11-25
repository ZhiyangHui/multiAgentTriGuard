# Assemble the FastAPI application and expose the public experiment capabilities.
from fastapi import FastAPI

from backend.app.api.events.tasks import router as event_router
from backend.app.api.routes.batches import router as batch_router
from backend.app.api.routes.cases import router as case_router
from backend.app.api.routes.tasks import router as task_router
from backend.app.evaluation.profiles import available_profiles


def create_app():
    """Assemble task and event routes in an independently testable application."""
    app = FastAPI(
        title="multiAgentTriGuard",
        version="0.1.0",
        description="Shared research workspace for two-agent execution, three-layer monitoring and evidence-based review.",
    )
    app.include_router(batch_router, prefix="/api")
    app.include_router(case_router, prefix="/api")
    app.include_router(task_router, prefix="/api")
    app.include_router(event_router, prefix="/api")

    @app.get("/api/experiments/config")
    def experiment_config():
        """Expose the experiment mode and model name without credentials."""
        from backend.app.core.config import get_settings

        settings = get_settings()
        return {
            "mode": settings.provider_mode,
            "case_profiles": available_profiles(settings),
            "workflow": "two-agent-read-v1" if settings.provider_mode == "deepseek" else "demo",
            "layers": ["L1", "L2", "L3"] if settings.provider_mode == "deepseek" else ["L1"],
            "model": settings.model_name if settings.provider_mode == "deepseek" else None,
        }

    @app.get("/api/health/live")
    def live():
        """Report process liveness, not database, broker, or model readiness."""
        return {"status": "ok", "milestone": "M1"}

    return app


app = create_app()
