import logging
import time
from uuid import UUID

from backend.app.domain.tasks import Status
from backend.app.orchestration.workflow import CloudWorkflow, DemoWorkflow
from backend.app.persistence.repositories.tasks import TaskRepository
from backend.app.persistence.session import session_factory
from workers.task_runner.app import celery_app, settings

logger = logging.getLogger(__name__)


@celery_app.task(name="triguard.execute")
def execute(task_id: str):
    """领取一次任务并执行选定流程，取消后的结果不再写回；当前无硬退出自动恢复。

    Claim and run a task without overwriting cancellation; hard-exit recovery is not yet implemented.
    """
    identity = UUID(task_id)
    factory = session_factory()
    with factory.begin() as session:
        repo = TaskRepository(session)
        if not repo.transition(identity, Status.QUEUED, Status.RUNNING):
            return  # 重复投递或已取消的任务不再领取执行。 / Duplicate deliveries and cancelled tasks do not execute twice.
        task = repo.get(identity)
        prompt, document = task.prompt, task.document
    started = time.perf_counter()
    try:
        if settings.provider_mode == "disabled":
            raise RuntimeError("Provider not configured")
        from backend.app.security.communication.guard import CommunicationGuard

        detector = None
        if settings.classifier_model_path:
            from backend.app.security.communication.transformer_detector import TransformerDetector

            detector = TransformerDetector(
                settings.classifier_model_path, settings.classifier_attack_label_id
            )
        guard = CommunicationGuard(detector, settings.classifier_threshold)
        if settings.provider_mode == "deepseek":
            from backend.app.providers.deepseek import DeepSeekProvider

            workflow = CloudWorkflow(DeepSeekProvider(settings), guard)
        else:
            workflow = DemoWorkflow(guard)
        outcome = workflow.run(prompt, document)
        status = Status.BLOCKED if outcome["blocked"] else Status.SUCCEEDED
        result = (
            {"mode": settings.provider_mode, "reasons": outcome["reasons"]}
            if outcome["blocked"]
            else outcome["result"]
        )
        # 记录本次工作流实测数据，不将排队时间当作执行耗时。 / Measure this workflow, excluding queue wait.
        result["metrics"] = {
            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            "input_characters": len(prompt) + len(document),
            "output_characters": len(result.get("text", "")),
            "model_calls": outcome.get("model_calls", 0),
            "tool_calls": 0,
            "checks": outcome.get("checks", []),
            "usage": outcome.get("usage", {}),
        }
        # 完成时再次匹配 running，用户已取消的任务不会被迟到结果改回成功。
        # Match running again at completion so late results cannot overwrite cancellation.
        with factory.begin() as session:
            TaskRepository(session).transition(identity, Status.RUNNING, status, result=result)
    except Exception as exc:
        from backend.app.providers.deepseek import ProviderError

        error_code = str(exc) if isinstance(exc, ProviderError) else "execution_unavailable"
        logger.error("Task execution failed: %s (%s)", identity, error_code)
        with factory.begin() as session:
            TaskRepository(session).transition(
                identity, Status.RUNNING, Status.FAILED, error_code=error_code
            )
