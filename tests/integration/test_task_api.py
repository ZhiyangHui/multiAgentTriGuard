from backend.app.domain.tasks import Status
from backend.app.persistence.repositories.tasks import TaskRepository


def test_auth_required(harness):
    """确认错误令牌不能读取任务。

    Verify that an invalid token cannot read tasks.
    """
    client, _ = harness
    assert client.get("/api/tasks", headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_create_cancel_terminal_replay(harness):
    """验证创建、取消、重复取消拒绝和事件断点重放。

    Verify creation, cancellation, terminal rejection, and cursor-based event replay.
    """
    client, _ = harness
    response = client.post("/api/tasks", json={"title": "Test", "prompt": "Summarize"})
    assert response.status_code == 201
    task = response.json()
    assert task["status"] == "queued"
    assert client.post(f"/api/tasks/{task['id']}/cancel").json()["status"] == "cancelled"
    assert client.post(f"/api/tasks/{task['id']}/cancel").status_code == 409
    response = client.get(f"/api/tasks/{task['id']}/events?after=1")
    assert "task.cancelled" in response.text
    assert "task.queued" not in response.text


def test_duplicate_claim_and_late_completion(harness):
    """确认任务只能领取一次，取消后迟到的完成结果不能覆盖终态。

    Verify single claiming and rejection of late completion after cancellation.
    """
    client, factory = harness
    task_id = client.post("/api/tasks", json={"title": "Test", "prompt": "Run"}).json()["id"]
    from uuid import UUID

    task_id = UUID(task_id)
    with factory.begin() as db:
        repo = TaskRepository(db)
        assert repo.transition(task_id, Status.QUEUED, Status.RUNNING)
        assert not repo.transition(task_id, Status.QUEUED, Status.RUNNING)
        assert repo.transition(task_id, Status.RUNNING, Status.CANCELLED)
        assert not repo.transition(task_id, Status.RUNNING, Status.SUCCEEDED)


def test_other_owner_not_visible(harness):
    """确保列表、详情和事件流都隐藏其他主体的数据。

    Ensure lists, details, and streams conceal another owner’s data.
    """
    client, factory = harness
    from backend.app.schemas.tasks import TaskCreate

    with factory.begin() as db:
        task = TaskRepository(db).create(
            "other-user", TaskCreate(title="Private", prompt="Private")
        )
        identity = task.id
    assert client.get(f"/api/tasks/{identity}").status_code == 404
    assert client.get(f"/api/tasks/{identity}/events").status_code == 404
    assert client.get("/api/tasks").json() == []
