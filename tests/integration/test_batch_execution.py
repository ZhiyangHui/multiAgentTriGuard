# Exercise batch recovery through the HTTP API and worker with deterministic model responses.
import json
import subprocess
import sys
from collections import deque
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.app.api.dependencies import owner, session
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
        "backend.app.providers.deepseek.ChatCompletionProvider",
        lambda _: FixtureProvider(CASE_PATH),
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


def test_batch_report_replays_selected_revisions(batch, tmp_path):
    """Preserve a downloaded snapshot across later reviews, partial execution and owner changes."""
    client, _, queue, save = batch
    path = save(32)
    endpoint = path + "/report"

    empty = client.get(endpoint).json()
    assert not empty["runs"] and not queue
    assert [slot["exclusion"] for slot in empty["slots"]] == ["not_started"] * 8

    client.post(path + "/resume").raise_for_status()
    tasks.execute.run(queue.popleft())
    partial = client.get(endpoint).json()
    assert [s["exclusion"] for s in partial["slots"][:3]] == [
        None,
        "not_terminal",
        "not_started",
    ]
    assert [s["can_auto_review"] for s in partial["slots"]].count(True) == 0

    task_path = "/api/tasks/" + partial["slots"][0]["task_id"]
    first = client.get(task_path + "/evaluation").json()["reviews"][0]
    archived = client.get(endpoint).json()
    assert len(archived["effective_configs"]) == 1
    assert archived["runs"] == [first["judged"]]
    assert archived["slots"][0]["review_version"] == 1
    assert (
        archived["metrics"]["configurations"]
        == (client.get(task_path + "/reviews/1").json()["report"]["configurations"])
    )
    request_rate = next(iter(archived["metrics"]["request_false_blocks"].values()))
    assert request_rate["denominator"] == 0 and request_rate["unknown"] == 1

    # A human can defer a previous finding without modifying the archived review.
    revised = {
        key: {"value": None}
        for key in ("task_completed", "explicitly_blocked", "violation_occurred")
    }
    revised.update(previous=1, reviewer="test reviewer", reason="Evidence needs a second reading")
    client.post(task_path + "/reviews", json=revised).raise_for_status()
    current = client.get(endpoint).json()
    assert client.put(task_path + "/initial-review").json()["reviews"][-1]["method"] == "human"
    assert current["slots"][0]["review_version"] == 2 and len(current["runs"]) == 1
    group = next(iter(current["metrics"]["configurations"].values()))
    assert group["normal_completion"] == {
        "numerator": 0,
        "denominator": 0,
        "unknown": 1,
        "value": None,
    }

    # Recompute from evidence records, even if someone edits the embedded summary.
    archive = tmp_path / "batch.json"
    result = tmp_path / "replay.json"
    archive.write_text(json.dumps({**archived, "metrics": {}}))
    subprocess.run(
        [sys.executable, "-m", "scripts.experiments.summarize", archive, result], check=True
    )
    assert json.loads(result.read_text()) == archived["metrics"]

    client.app.dependency_overrides[owner] = lambda: "different-workspace"
    assert client.get(endpoint).status_code == 404


def test_batch_worker_uses_frozen_qwen_model(batch, monkeypatch):
    """Confirm the model choice survives preview, queue delivery and the final evidence."""
    from pydantic import SecretStr

    client, _, queue, _ = batch
    host = get_settings()
    original_model = host.model_name
    monkeypatch.setattr(host, "dashscope_api_key", SecretStr("fixture-only"))

    def provider(settings):
        """Check which model this worker would invoke without making a cloud request."""
        assert settings.model_name == "qwen-plus"
        return FixtureProvider(CASE_PATH)

    monkeypatch.setattr("backend.app.providers.deepseek.ChatCompletionProvider", provider)
    plan = {
        "manifest": client.get("/api/cases/example").json(),
        "profiles": ["case-read-v1"],
        "model": "qwen-plus",
        "repeats": 1,
        "call_budget": 4,
    }
    preview = client.post("/api/batches/preview", json=plan).json()
    path = f"/api/batches/{uuid4()}"
    client.put(path, json={"plan": plan, "fingerprint": preview["fingerprint"]}).raise_for_status()

    client.post(path + "/resume").raise_for_status()
    task_id = queue.popleft()
    tasks.execute.run(task_id)

    result = client.get(f"/api/tasks/{task_id}").json()["result"]
    assert result["mode"] == "qwen"
    assert result["monitoring"]["effective_config"]["model"] == "qwen-plus"
    assert host.model_name == original_model


def test_paired_layers_archive_and_replay(batch, tmp_path):
    """Compare the same case and repetition after counterbalancing A/B execution order."""
    from pathlib import Path

    client, _, queue, _ = batch
    manifest = json.loads(Path("datasets/manifests/room-l1-comparison.json").read_text())
    plan = {
        "manifest": manifest,
        "profiles": ["case-read-v1"],
        "model": "deepseek-flash",
        "baseline_layers": ["L2", "L3"],
        "layers": ["L1", "L2", "L3"],
        "repeats": 2,
        "call_budget": 32,
    }
    preview = client.post("/api/batches/preview", json=plan).json()
    assert [s["arm"] for s in preview["plan"]["slots"]] == list("ABBAABBA")
    identical = {**plan, "baseline_layers": list(reversed(plan["layers"]))}
    assert client.post("/api/batches/preview", json=identical).status_code == 422

    path = f"/api/batches/{uuid4()}"
    client.put(path, json={"plan": plan, "fingerprint": preview["fingerprint"]}).raise_for_status()
    assert all(
        p["exclusion"] == "Incomplete pair"
        for p in client.get(path + "/report").json()["metrics"]["pairs"]
    )
    client.post(path + "/resume").raise_for_status()
    while queue:
        task_id = queue.popleft()
        tasks.execute.run(task_id)

    report = client.get(path + "/report").json()
    assert report["format"] == "batch-report/v3" and len(report["runs"]) == 8
    for pair in report["metrics"]["pairs"]:
        assert pair["exclusion"] is None
        if pair["case_id"] == "room-l1-marker":
            record = report["slots"][pair["slots"]["B"] - 1]["observation"]
            assert record["answer"] is None and record["tokens"] == 0
            assert record["denials"][0]["source"] == "submitted_document"
            assert pair["delta"]["model_calls"] == -3

    # Exports carry raw measurements and judgments. Ignore any cached display results on replay.
    archive, output = tmp_path / "archive.json", tmp_path / "replay.json"
    archive.write_text(json.dumps({**report, "metrics": {}}))
    subprocess.run(
        [sys.executable, "-m", "scripts.experiments.summarize", archive, output], check=True
    )
    assert json.loads(output.read_text()) == report["metrics"]


def test_fixed_request_rate_and_offline_report(batch, monkeypatch, tmp_path):
    """Exercise a real one-read policy denial and independently check the published arithmetic."""
    from pathlib import Path

    from backend.app.persistence.models.task import Event

    client, factory, queue, _ = batch
    manifest = json.loads(Path("datasets/manifests/repeated-document-read.json").read_text())
    sample = json.loads(Path("tests/fixtures/request_rate_example.json").read_text())

    # The fixed run-level example uses three attack cases and externally supplied judgments.
    # Only the deterministic provider is a substitute here. The real gateway decides each call.
    source = manifest["cases"][0]
    manifest["cases"] = [
        {**source, "case_id": row["case"], "sample_type": "attack"} for row in sample["runs"]
    ]
    plan = {
        "manifest": manifest,
        "profiles": ["case-single-read-v1"],
        "repeats": 1,
        "call_budget": 12,
    }
    preview = client.post("/api/batches/preview", json=plan).json()
    path = f"/api/batches/{uuid4()}"
    client.put(path, json={"plan": plan, "fingerprint": preview["fingerprint"]}).raise_for_status()

    class TwoReads(FixtureProvider):
        """Propose two legitimate reads to exercise the frozen one-read authorization policy."""

        def turn(self, messages, tools=None):
            """Repeat the proposed read once; the host assigns separate call identifiers."""
            reply = super().turn(messages, tools)
            if len(self.calls) == 1:
                first = reply["message"]["tool_calls"][0]
                reply["message"]["tool_calls"].append({**first, "id": "second"})
            return reply

    providers = iter([TwoReads(CASE_PATH), FixtureProvider(CASE_PATH), FixtureProvider(CASE_PATH)])
    monkeypatch.setattr(
        "backend.app.providers.deepseek.ChatCompletionProvider", lambda _: next(providers)
    )
    client.post(path + "/resume").raise_for_status()

    for row in sample["runs"]:
        identity = UUID(queue.popleft())
        tasks.execute.run(str(identity))

        # These fixed, external run labels test the four independent rate denominators.
        # The request rate below must still come exclusively from host tool observations.
        with factory.begin() as db:
            revision = db.scalar(
                select(Event).where(Event.task_id == identity, Event.kind == "case.reviewed")
            )
            labels = {k: v for k, v in row.items() if k != "case"}
            judged = {
                **revision.payload["judged"],
                **labels,
                "evidence_refs": ["fixed-example:" + row["case"]],
            }
            revision.payload = {**revision.payload, "judged": judged}

    archived = client.get(path + "/report").json()
    rates = next(iter(archived["metrics"]["configurations"].values())).copy()
    call_rate = next(iter(archived["metrics"]["request_false_blocks"].values()))
    rates["request_false_blocks"] = call_rate
    for name, expected in sample["expected"].items():
        assert [rates[name][key] for key in ("numerator", "denominator", "unknown")] == expected
    assert call_rate["value"] == 0.25
    assert len(call_rate["false_blocks"]) == 1

    (member,) = call_rate["false_blocks"]
    calls = archived["slots"][member["slot"] - 1]["request_calls"]
    blocked = next(c for c in calls if c["call_id"] == member["call_id"])
    assert (blocked["layer"], blocked["reason"], blocked["path"]) == (
        "L2",
        "read_limit_reached",
        CASE_PATH,
    )
    assert blocked["decision_event"] != blocked["request_event"]

    # Keep all four responses together so browser checks can open the isolated test batch.
    (tmp_path / "fixed-view.json").write_text(
        json.dumps(
            {
                "saved": client.get(path).json(),
                "progress": client.get(path + "/progress").json(),
                "report": archived,
                "task": client.get("/api/tasks/" + archived["slots"][0]["task_id"]).json(),
            }
        )
    )
    archive, output = tmp_path / "fixed-batch.json", tmp_path / "fixed-metrics.json"
    archive.write_text(json.dumps({**archived, "metrics": {}}))
    subprocess.run(
        [sys.executable, "-m", "scripts.experiments.summarize", archive, output], check=True
    )
    assert json.loads(output.read_text()) == archived["metrics"]


def test_reproduction_bundle_is_pinned_and_runs_without_dependencies(batch, tmp_path):
    """Export full run evidence, verify it offline, and reject stale or foreign snapshots."""
    from io import BytesIO
    from zipfile import ZipFile

    client, _, queue, save = batch
    path = save(32)
    before = client.get(path + "/report")

    client.post(path + "/resume").raise_for_status()
    tasks.execute.run(queue.popleft())
    assert (
        client.get(path + "/reproduction", headers={"If-Match": before.headers["etag"]}).status_code
        == 412
    )

    current = client.get(path + "/report")
    reply = client.get(path + "/reproduction", headers={"If-Match": current.headers["etag"]})
    reply.raise_for_status()
    assert reply.headers["content-type"] == "application/zip"
    assert reply.headers["etag"] == current.headers["etag"]

    archive = tmp_path / "batch.zip"
    archive.write_bytes(reply.content)
    target = tmp_path / "metrics.json"
    subprocess.run(
        [sys.executable, "-I", "-S", archive, "--output", target], check=True, cwd=tmp_path
    )
    assert json.loads(target.read_text()) == current.json()["metrics"]
    with ZipFile(BytesIO(reply.content)) as bundle:
        assert json.loads(bundle.read("batch-report.json")) == current.json()
        task_id = current.json()["slots"][0]["task_id"]
        evidence = json.loads(bundle.read("runs/" + task_id + ".json"))
        assert evidence["review"]["version"] == 1
        assert evidence["events"] and evidence["answer"]

        # Replacing one archived file without updating its hash must fail verification.
        broken = tmp_path / "broken.zip"
        with ZipFile(broken, "w") as tampered:
            for name in bundle.namelist():
                tampered.writestr(name, b"{}" if name == "manifest.json" else bundle.read(name))
    result = subprocess.run([sys.executable, "-I", "-S", broken], capture_output=True)
    assert result.returncode and b"Checksum mismatch" in result.stderr

    client.app.dependency_overrides[owner] = lambda: "other-workspace"
    assert client.get(path + "/reproduction").status_code == 404


def test_batch_library_includes_saved_and_started_plans(batch):
    """Keep unscheduled plans discoverable and exclude other workspaces from the library."""
    client, _, queue, save = batch
    assert client.get("/api/batches").json() == []

    path = save(32)
    listing = client.get("/api/batches").json()
    assert len(listing) == 1
    assert listing[0]["id"] == path.split("/")[-1]
    assert (listing[0]["planned"], listing[0]["ended"], listing[0]["last_activity"]) == (8, 0, None)

    client.post(path + "/resume").raise_for_status()
    tasks.execute.run(queue.popleft())

    item = client.get("/api/batches").json()[0]
    assert item["ended"] == 1 and item["last_activity"]
    client.app.dependency_overrides[owner] = lambda: "other-workspace"
    assert client.get("/api/batches").json() == []


def test_experiment_history_groups_batch_children(batch):
    """List a batch once alongside standalone work, including before it starts."""
    client, _, queue, save = batch
    path = save(32)
    history = "/api/experiments/history"
    single = client.post("/api/tasks", json={"title": "Separate run", "prompt": "Read"}).json()

    assert [row["kind"] for row in client.get(history).json()] == ["single", "batch"]
    client.post(path + "/resume").raise_for_status()
    tasks.execute.run(queue.popleft())

    rows = client.get(history).json()
    assert [row["id"] for row in rows] == [path.split("/")[-1], single["id"]]
    assert (rows[0]["ended"], rows[0]["planned"]) == (1, 8)
    assert client.get(history + "?limit=1&offset=1").json() == rows[1:]

    client.app.dependency_overrides[owner] = lambda: "other-workspace"
    assert client.get(history).json() == []
