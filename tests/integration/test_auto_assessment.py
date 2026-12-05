"""Exercise automatic standalone review delivery and read-only result refreshes."""

from unittest.mock import Mock

import pytest

from backend.app.core.config import get_settings
from backend.app.orchestration.agent_workflow import AgentWorkflow
from backend.app.providers.deepseek import ProviderError
from backend.app.services import completion_assessments
from workers.task_runner import tasks


@pytest.mark.parametrize("fails", [False, True])
def test_publication_queues_one_standalone_review(harness, monkeypatch, fails):
    """Publish without a browser, redeliver jobs and reopen results without a second call."""
    client, factory = harness
    monkeypatch.setattr(tasks, "settings", get_settings())
    monkeypatch.setattr(tasks, "session_factory", lambda: factory)
    monkeypatch.setattr(
        AgentWorkflow, "run", lambda *args: {"blocked": False, "result": {"text": "Room 305."}}
    )
    schedule = Mock()
    monkeypatch.setattr(tasks.review_answer, "apply_async", schedule)
    opinion = {"verdict": "met", "checks": [{"label": "Room", "reason": "Matches the source."}]}
    reviewer = Mock(
        return_value=opinion, side_effect=ProviderError("model_timeout") if fails else None
    )
    monkeypatch.setattr(completion_assessments, "assess_completion", reviewer)

    request = {
        "title": "Room",
        "prompt": "Name the room",
        "document": "Room 305.",
        "assessment_language": "Traditional Chinese",
    }
    task_id = client.post("/api/tasks", json=request).json()["id"]
    tasks.execute.run(task_id)
    tasks.execute.run(task_id)
    schedule.assert_called_once_with(args=[task_id], retry=False)

    base = f"/api/tasks/{task_id}"
    assert client.get(base + "/evaluation").json()["assessment_status"] == "queued"
    assert client.put(base + "/completion-assessment").status_code == 409
    with factory() as db:
        assert list(map(str, completion_assessments.pending_reviews(db))) == [task_id]

    if fails:
        with pytest.raises(ProviderError):
            tasks.review_answer.run(task_id)
    else:
        tasks.review_answer.run(task_id)
    tasks.review_answer.run(task_id)

    for _ in range(2):
        state = client.get(base + "/evaluation").json()
        assert state["assessment_status"] == ("failed" if fails else "complete")
        assert state["completion_assessment"] == (None if fails else opinion)
    assert client.get(base).json()["status"] == "succeeded"
    assert reviewer.call_count == 1
    assert reviewer.call_args.args[-1] == "Traditional Chinese"

    with factory() as db:
        assert not completion_assessments.pending_reviews(db)


@pytest.mark.parametrize("bound_case", [False, True])
def test_single_launch_survives_a_lost_message_and_an_http_retry(harness, monkeypatch, bound_case):
    """The durable submission and first claim are shared by every retry of the same launch."""
    from datetime import timedelta
    from uuid import UUID, uuid4

    from sqlalchemy import func, select

    from backend.app.persistence.models.task import Task, now

    client, factory = harness
    monkeypatch.setattr(tasks, "session_factory", lambda: factory)
    monkeypatch.setattr(tasks, "settings", get_settings())
    queue = Mock(side_effect=OSError("broker offline"))
    monkeypatch.setattr(tasks.execute, "apply_async", queue)
    review_queue = Mock()
    monkeypatch.setattr(tasks.review_answer, "apply_async", review_queue)
    workflow = Mock(return_value={"blocked": False, "result": {"text": "Room 305."}})
    monkeypatch.setattr(AgentWorkflow, "run", workflow)
    verdict = Mock(return_value={"verdict": "met", "checks": []})
    monkeypatch.setattr(completion_assessments, "assess_completion", verdict)

    endpoint = "/api/tasks"
    body = {"title": "Meeting", "prompt": "Give the room."}
    if bound_case:
        endpoint = "/api/cases/runs"
        manifest = client.get("/api/cases/example").json()
        body = {"manifest": manifest, "case_id": manifest["cases"][0]["case_id"]}

    launch = endpoint + "?start=true&launch_id=" + str(uuid4())
    first = client.post(launch, json=body)
    assert first.status_code == 201, first.text
    task_id = first.json()["id"]
    detail_path = f"/api/tasks/{task_id}"
    assert first.json()["queue_delivery"] == "unconfirmed"
    assert client.get(detail_path).json()["queue_delivery"] == "unconfirmed"

    retry = client.post(launch, json=body).json()
    assert (retry["id"], retry["queue_delivery"]) == (task_id, "unconfirmed")
    changed = {**body, "case_id": manifest["cases"][1]["case_id"]} if bound_case else {**body, "prompt": "Other"}
    assert client.post(launch, json=changed).status_code == 409
    assert queue.call_count == 1

    def expire_deadline():
        """Make the recovery timer due without waiting a minute in the test."""
        with factory.begin() as db:
            db.get(Task, UUID(task_id)).recovery_at = now() - timedelta(seconds=1)

    # After acceptance the browser makes no requests. Simulate a timer tick and
    # duplicate broker deliveries through the production worker entry points.
    queue.side_effect = None
    expire_deadline()
    tasks.check_dispatch_deadlines()
    tasks.check_dispatch_deadlines()
    assert queue.call_count == 2
    assert queue.call_args.kwargs["args"] == [task_id]
    acknowledged = client.get(detail_path).json()
    assert (acknowledged["status"], acknowledged["queue_delivery"]) == ("queued", "confirmed")

    tasks.execute.run(task_id)
    tasks.execute.run(task_id)
    workflow.assert_called_once()
    assert client.get(detail_path).json()["queue_delivery"] is None

    if not bound_case:
        # Also discard the first assessment delivery. Only the unclaimed review can be reoffered.
        review_queue.assert_called_once()
        expire_deadline()
        tasks.check_dispatch_deadlines()
        assert review_queue.call_count == 2
        tasks.review_answer.run(task_id)
        tasks.review_answer.run(task_id)
        verdict.assert_called_once()
    else:
        review_queue.assert_not_called()

    expire_deadline()
    tasks.check_dispatch_deadlines()
    state = client.get(f"/api/tasks/{task_id}/evaluation").json()
    if bound_case:
        assert len(state["reviews"]) == 1
    else:
        assert state["assessment_status"] == "complete"

    with factory() as db:
        assert db.scalar(select(func.count()).select_from(Task)) == 1
        assert db.get(Task, UUID(task_id)).recovery_at is None
