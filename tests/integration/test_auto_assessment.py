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
