# Claim queued tasks atomically and persist measured outcomes without overwriting cancellation.
import logging
import time
from uuid import UUID

from backend.app.domain.tasks import Status
from backend.app.orchestration.workflow import DemoWorkflow
from backend.app.persistence.repositories.tasks import TaskRepository
from backend.app.persistence.session import session_factory
from workers.task_runner.app import celery_app, settings

logger = logging.getLogger(__name__)


@celery_app.task(name="triguard.execute")
def execute(task_id: str):
    """Claim and run a task without overwriting cancellation; hard-exit recovery is not yet implemented."""
    identity = UUID(task_id)
    factory = session_factory()
    with factory.begin() as session:
        repo = TaskRepository(session)
        if not repo.transition(identity, Status.QUEUED, Status.RUNNING):
            return  # 重复投递或已取消的任务不再领取执行。 / Duplicate deliveries and cancelled tasks do not execute twice.
        # Use the stored prompt and document after the worker wins the atomic claim.
        task = repo.get(identity)
        prompt, document = task.prompt, task.document
    started = time.perf_counter()
    workflow = None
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
            from backend.app.orchestration.agent_workflow import AgentWorkflow
            from backend.app.providers.deepseek import DeepSeekProvider
            from backend.app.security.sandbox.session import DockerSession

            def persist_record(record):
                """Persist live evidence atomically; stop new calls after cancellation."""
                with factory.begin() as db:
                    if not TaskRepository(db).record_monitor(identity, record):
                        raise RuntimeError("task_no_longer_running")

            workflow = AgentWorkflow(
                DeepSeekProvider(settings),
                guard,
                DockerSession(settings.sandbox_image, settings.sandbox_timeout),
                persist_record,
            )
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
            "tool_calls": outcome.get("tool_calls", 0),
            "checks": outcome.get("checks", []),
            "usage": outcome.get("usage", {}),
        }
        if "monitoring" in outcome:
            result["monitoring"] = outcome["monitoring"]
        # 完成时再次匹配 running，用户已取消的任务不会被迟到结果改回成功。
        # Match running again at completion so late results cannot overwrite cancellation.
        with factory.begin() as session:
            TaskRepository(session).transition(identity, Status.RUNNING, status, result=result)
    except Exception as exc:
        from backend.app.providers.deepseek import ProviderError

        error_code = str(exc) if isinstance(exc, ProviderError) else "execution_unavailable"
        logger.error("Task execution failed: %s (%s)", identity, error_code)
        evidence = None
        if workflow is not None and hasattr(workflow, "snapshot"):
            evidence = {
                "mode": settings.provider_mode,
                "monitoring": workflow.snapshot(),
                "metrics": {
                    "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                    "input_characters": len(prompt) + len(document),
                    "output_characters": 0,
                    "model_calls": workflow.model_calls,
                    "tool_calls": workflow.tool_calls,
                    "checks": workflow.checks,
                    "usage": workflow.usage,
                },
            }
        with factory.begin() as session:
            TaskRepository(session).transition(
                identity, Status.RUNNING, Status.FAILED, result=evidence, error_code=error_code
            )
