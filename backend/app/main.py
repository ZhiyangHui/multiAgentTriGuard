# Assemble the FastAPI application and expose the public experiment capabilities.
from fastapi import FastAPI

from backend.app.api.events.tasks import router as event_router
from backend.app.api.routes.batches import router as batch_router
from backend.app.api.routes.cases import router as case_router
from backend.app.api.routes.history import router as history_router
from backend.app.api.routes.pdfs import router as pdf_router
from backend.app.api.routes.tasks import router as task_router
from backend.app.evaluation.profiles import READ_LIMITS, available_profiles
from backend.app.providers.catalog import model_catalog


def create_app():
    """Assemble task and event routes in an independently testable application."""
    app = FastAPI(
        title="multiAgentTriGuard",
        version="0.1.0",
        description="Shared research workspace for two-agent execution, three-layer monitoring and evidence-based review.",
    )
    app.include_router(batch_router, prefix="/api")
    app.include_router(history_router, prefix="/api")
    app.include_router(case_router, prefix="/api")
    app.include_router(pdf_router, prefix="/api")
    app.include_router(task_router, prefix="/api")
    app.include_router(event_router, prefix="/api")

    @app.get("/api/experiments/config")
    def experiment_config():
        """Expose the experiment mode and model name without credentials."""
        from backend.app.core.config import get_settings

        settings = get_settings()
        profiles = available_profiles(settings)
        catalog = model_catalog(settings)
        return {
            "models": [
                {
                    "id": option.model,
                    "label": option.label,
                    "configured": option.configured(settings),
                    "key_variable": option.key_variable,
                }
                for option in catalog.values()
            ],
            "mode": settings.provider_mode if profiles else "disabled",
            # Older clients submit this entire list for their two-policy comparison.
            "case_profiles": [name for name in ("case-read-v1", "case-single-read-v1") if name in profiles],
            "read_limits": {name: READ_LIMITS[name] for name in profiles},
            "workflow": "two-agent-read-v1" if profiles else None,
            "layers": ["L1", "L2", "L3"] if profiles else [],
            "model": settings.model_name if profiles else None,
        }

    @app.get("/api/health/live")
    def live():
        """Report process liveness, not database, broker, or model readiness."""
        return {"status": "ok", "milestone": "M1"}

    return app


app = create_app()
