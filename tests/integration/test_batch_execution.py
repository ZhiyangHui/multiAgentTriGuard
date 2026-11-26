# Exercise batch recovery through the HTTP API and worker with deterministic model responses.
from collections import deque
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.app.api.dependencies import session
from backend.app.core.config import get_settings
from backend.app.main import create_app
from backend.app.persistence.models.task import BatchSlot, Task, now
from backend.app.providers.deepseek import ProviderError
from backend.app.security.sandbox.session import CASE_PATH
from tests.unit.test_agent_workflow import FixtureProvider, FixtureSandbox
from workers.task_runner import tasks


class CaseSandbox(FixtureSandbox):
    """Bind the test sandbox to the same document the API saved for this case."""

    input_path = CASE_PATH
    evidence = {"image_id": "sha256:" + "a" * 64}

    def __init__(self, image, timeout, *, document):
        """Store the supplied case independently for each worker invocation."""
        super().__init__()
        self.document = document

    def execute(self, request):
        """Return the case document through the ordinary authorized read path."""
        return {"content": self.document}


@pytest.fixture
def batch(harness, monkeypatch):
    """Replace network delivery with a controllable queue while keeping task claims real."""
    client, factory = harness
    host = get_settings()
    monkeypatch.setattr(host, "provider_mode", "deepseek")
    monkeypatch.setattr(host, "classifier_model_path", None)
    monkeypatch.setattr(tasks, "settings", host)
    monkeypatch.setattr(tasks, "session_factory", lambda: factory)
    monkeypatch.setattr("backend.app.security.sandbox.session.DockerSession", CaseSandbox)
    monkeypatch.setattr(
        "backend.app.providers.deepseek.DeepSeekProvider", lambda _: FixtureProvider(CASE_PATH)
    )

    queue = deque()
    monkeypatch.setattr(tasks.execute, "apply_async", lambda args, retry: queue.append(args[0]))

    def save(budget):
        """Freeze eight ordered slots from the shipped two-case manifest."""
        plan = {
            "manifest": client.get("/api/cases/example").json(),
            "profiles": ["case-read-v1", "case-single-read-v1"],
            "repeats": 2,
            "call_budget": budget,
        }
        fingerprint = client.post("/api/batches/preview", json=plan).json()["fingerprint"]
        path = f"/api/batches/{uuid4()}"
        assert client.put(path, json={"plan": plan, "fingerprint": fingerprint}).status_code == 200
        return path

    return client, factory, queue, save


def test_resume_after_three_runs(batch):
    """Restart the API after three completions and simulate a lost fourth delivery."""
    client, factory, queue, save = batch
    path = save(32)
    assert client.get(path + "/progress").json()["slots"] == []

    assert client.post(path + "/resume").status_code == 200
    for _ in range(3):
        tasks.execute.run(queue.popleft())

    first = client.get(path + "/progress").json()["slots"]
    assert [row["status"] for row in first] == ["succeeded"] * 3 + ["queued"]
    lost = queue.popleft()

    # Construct a fresh API instance with only the original database dependency.
    app = create_app()
    app.dependency_overrides[session] = client.app.dependency_overrides[session]
    with TestClient(app) as reopened:
        assert reopened.get(path + "/progress").json()["slots"] == first
        reopened.post(path + "/resume").raise_for_status()
        reopened.post(path + "/resume").raise_for_status()
        assert list(queue) == [lost, lost]

        while queue:
            tasks.execute.run(queue.popleft())

        final = reopened.get(path + "/progress").json()
        assert final["state"] == "finished" and len(final["slots"]) == 8
        assert final["slots"][:3] == first[:3]
        assert all(row["attempts"] == 1 for row in final["slots"])
        assert len({row["task_id"] for row in final["slots"]}) == 8

        reopened.post(path + "/resume").raise_for_status()
        assert not queue
        for row in final["slots"]:
            endpoint = f"/api/tasks/{row['task_id']}"
            detail = reopened.get(endpoint).json()
            assert detail["result"]["metrics"]["model_calls"] == row["calls_started"]
            assert reopened.get(endpoint + "/evaluation").json()["binding"]["requested_config"]


def test_budget_and_unknown_response(batch, monkeypatch):
    """Count an unanswered call once and pause before an unaffordable second run."""
    client, _, queue, save = batch
    path = save(4)

    def timeout(*args, **kwargs):
        """Model a lost response after the durable request marker."""
        raise ProviderError("model_timeout")

    monkeypatch.setattr(FixtureProvider, "turn", timeout)
    client.post(path + "/resume").raise_for_status()
    tasks.execute.run(queue.popleft())

    state = client.post(path + "/resume").json()
    assert state["state"] == "budget_paused" and state["remaining"] == 3
    assert state["slots"][0]["status"] == "needs_review"
    assert state["slots"][0]["calls_started"] == state["slots"][0]["attempts"] == 1
    assert not queue

    empty = save(0)
    assert client.post(empty + "/resume").json()["slots"] == []
    assert not queue


def test_interrupted_claim_and_broker_failure(batch, monkeypatch):
    """Fence a stale claimant and reuse the same queued ID after broker failure."""
    client, factory, queue, save = batch
    path = save(32)

    with monkeypatch.context() as local:

        def unavailable(*args, **kwargs):
            """Simulate failure before a broker receipt is observed."""
            raise OSError("broker offline")

        local.setattr(tasks.execute, "apply_async", unavailable)
        assert client.post(path + "/resume").status_code == 503

    original = client.get(path + "/progress").json()["slots"][0]["task_id"]
    client.post(path + "/resume").raise_for_status()
    assert queue.popleft() == original

    with factory.begin() as db:
        task = db.get(Task, UUID(original))
        task.status = "running"
        task.updated_at = now()
        slot = db.scalar(select(BatchSlot).where(BatchSlot.task_id == task.id))
        slot.attempts, slot.calls_started, slot.pending_call = 1, 1, "unanswered"

    assert client.post(path + "/resume").json()["state"] == "running"
    assert not queue

    with factory.begin() as db:
        db.get(Task, UUID(original)).updated_at = now() - timedelta(minutes=6)

    state = client.post(path + "/resume").json()
    assert [row["status"] for row in state["slots"]] == ["needs_review", "queued"]
    assert list(queue) == [state["slots"][1]["task_id"]]
    assert client.get("/api/tasks/" + original).json()["error_code"] == "batch_worker_interrupted"
