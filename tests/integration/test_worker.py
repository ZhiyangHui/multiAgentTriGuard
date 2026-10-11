from backend.app.domain.tasks import Status
from backend.app.persistence.repositories.tasks import TaskRepository
from backend.app.schemas.tasks import TaskCreate
from workers.task_runner import tasks


def test_worker_demo_and_duplicate_delivery(harness, monkeypatch):
    """重复投递演示任务，确认只产生一次运行和完成事件。

    Deliver a demo task twice and verify only one execution and completion event.
    """
    _, factory = harness
    monkeypatch.setattr(tasks, "session_factory", lambda: factory)
    monkeypatch.setattr(tasks.settings, "provider_mode", "demo")
    with factory.begin() as db:
        task = TaskRepository(db).create(
            "local-developer", TaskCreate(title="demo", prompt="summarize", document="notes")
        )
        identity = task.id
    tasks.execute.run(str(identity))
    tasks.execute.run(str(identity))
    with factory() as db:
        repo = TaskRepository(db)
        task = repo.get(identity)
        assert task.status == Status.SUCCEEDED
        assert task.result["mode"] == "demo"
        metrics = task.result["metrics"]
        assert metrics["duration_ms"] >= 0
        assert metrics["model_calls"] == metrics["tool_calls"] == 0
        assert metrics["input_characters"] == len("summarize") + len("notes")
        assert metrics["output_characters"] == len("notes")
        assert len(metrics["checks"]) == 2
        assert all(check["allowed"] for check in metrics["checks"])
        assert [e.kind for e in repo.events(identity)] == [
            "task.queued",
            "task.running",
            "task.succeeded",
        ]


def test_unconfigured_provider_fails_closed(harness, monkeypatch):
    """模型未启用时明确失败，不伪造成功结果。

    Fail explicitly when the provider is disabled rather than manufacturing success.
    """
    _, factory = harness
    monkeypatch.setattr(tasks, "session_factory", lambda: factory)
    monkeypatch.setattr(tasks.settings, "provider_mode", "disabled")
    with factory.begin() as db:
        task = TaskRepository(db).create(
            "local-developer", TaskCreate(title="disabled", prompt="run")
        )
        identity = task.id
    tasks.execute.run(str(identity))
    with factory() as db:
        task = TaskRepository(db).get(identity)
        assert task.status == Status.FAILED
        assert task.result is None
