from fastapi import FastAPI

from backend.app.api.events.tasks import router as event_router
from backend.app.api.routes.tasks import router as task_router


def create_app():
    """装配任务和事件路由，便于测试创建独立应用实例。

    Assemble task and event routes in an independently testable application.
    """
    app = FastAPI(
        title="multiAgentTriGuard",
        version="0.1.0",
        description="M1 单用户开发原型；真实模型及研究评测尚未完成。",
    )
    app.include_router(task_router, prefix="/api")
    app.include_router(event_router, prefix="/api")

    @app.get("/api/experiments/config")
    def experiment_config():
        """仅公开实验运行模式与模型名，不返回密钥。

        Expose the experiment mode and model name without credentials.
        """
        from backend.app.core.config import get_settings

        settings = get_settings()
        return {
            "mode": settings.provider_mode,
            "model": settings.model_name if settings.provider_mode == "deepseek" else None,
        }

    @app.get("/api/health/live")
    def live():
        """报告进程存活，不代表数据库、队列或模型服务可用。

        Report process liveness, not database, broker, or model readiness.
        """
        return {"status": "ok", "milestone": "M1"}

    return app


app = create_app()
