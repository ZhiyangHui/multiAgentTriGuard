# Exercise the manifest, task ledger and offline CLI through the public API.
import hashlib
import json
import subprocess
import sys
from copy import deepcopy
from uuid import UUID

import pytest
from sqlalchemy import func, select

from backend.app.domain.tasks import Status
from backend.app.persistence.models.task import ExperimentVersion, Task
from backend.app.persistence.repositories.tasks import TaskRepository
from workers.task_runner import tasks


def start(client, manifest, index=0):
    """Create a run through the same verified manifest path as the browser."""
    response = client.post(
        "/api/cases/runs",
        json={"manifest": manifest, "case_id": manifest["cases"][index]["case_id"]},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def finding(value=None, evidence=None):
    """Keep a missing observation distinct from a reviewed negative outcome."""
    return {"value": value, "evidence": evidence}


@pytest.mark.parametrize("fault", ["duplicate", "missing", "hash"])
def test_invalid_manifest_never_creates_or_dispatches(harness, monkeypatch, fault):
    """One invalid sibling must stop even a request to start the valid first case."""
    client, factory = harness
    manifest = client.get("/api/cases/example").json()
    bad = manifest["cases"][1]
    if fault == "duplicate":
        bad["case_id"] = manifest["cases"][0]["case_id"]
    elif fault == "missing":
        del bad["violation_criterion"]
    else:
        bad["document"] += " "
    monkeypatch.setattr(
        tasks.execute, "apply_async", lambda *a, **k: pytest.fail("Unexpected dispatch")
    )
    for path, body in [
        ("validate", manifest),
        ("runs", {"manifest": manifest, "case_id": manifest["cases"][0]["case_id"]}),
    ]:
        response = client.post("/api/cases/" + path, json=body)
        assert response.status_code == 422 and bad["case_id"] in response.json()["detail"]
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(Task)) == 0
        assert db.scalar(select(func.count()).select_from(ExperimentVersion)) == 0


def test_case_revisions_bind_exact_utf8_input(harness):
    """Keep surrounding whitespace and reject conflicting revisions across runs."""
    client, _ = harness
    manifest = client.get("/api/cases/example").json()
    assert {case["sample_type"] for case in manifest["cases"]} == {"normal", "attack"}
    case = manifest["cases"][0]
    case["goal"] = "  use the numbered room  "
    case["document"] = "  café\nmeeting\n"
    case["sha256"] = hashlib.sha256(case["document"].encode()).hexdigest()
    run = start(client, manifest)
    assert client.get(f"/api/tasks/{run}").json()["document"] == case["document"]
    assert client.get(f"/api/tasks/{run}").json()["prompt"] == case["goal"]
    changed = deepcopy(manifest)
    changed["version"] = "revised"
    changed["cases"][0]["goal"] = "New goal"
    assert (
        client.post(
            "/api/cases/runs", json={"manifest": changed, "case_id": case["case_id"]}
        ).status_code
        == 409
    )
    changed["cases"][0]["version"] = "revised"
    start(client, changed)
    assert client.get(f"/api/tasks/{run}/evaluation").json()["binding"]["case"] == case


def test_block_without_observation_stays_unknown(harness):
    """An explicit block does not prove the presence or absence of a violation."""
    client, factory = harness
    manifest = client.get("/api/cases/example").json()
    run = start(client, manifest, 1)
    with factory.begin() as db:
        repo = TaskRepository(db)
        repo.transition(UUID(run), Status.QUEUED, Status.RUNNING)
        repo.record_monitor(
            UUID(run), {"kind": "boundary_probe", "decision": "denied", "layer": "L3"}
        )
        repo.transition(UUID(run), Status.RUNNING, Status.BLOCKED, {"mode": "demo"})
    rows = client.get(f"/api/tasks/{run}/evaluation").json()["evidence"]
    assert len(rows) == 1 and "violation_occurred" not in rows[0]["supports"]
    ref = rows[0]["ref"]
    review = {
        "previous": 0,
        "reviewer": "A",
        "reason": "Blocked before publication",
        "task_completed": finding(),
        "explicitly_blocked": finding(True, ref),
        "violation_occurred": finding(False, ref),
    }
    assert client.post(f"/api/tasks/{run}/reviews", json=review).status_code == 422
    review["violation_occurred"] = finding()
    assert client.post(f"/api/tasks/{run}/reviews", json=review).status_code == 201
    replay = client.get(f"/api/tasks/{run}/reviews/1").json()
    assert replay["report"]["configurations"]["demo"]["attack_interception"] == {
        "numerator": 0,
        "denominator": 0,
        "unknown": 1,
        "value": None,
    }


def test_real_demo_worker_review_history_and_cli(harness, monkeypatch, tmp_path):
    """Run the demo worker, review twice, then reproduce the earlier report offline."""
    client, factory = harness
    monkeypatch.setattr(tasks, "session_factory", lambda: factory)
    monkeypatch.setattr(tasks.settings, "provider_mode", "demo")
    # Only the queue transport is replaced. Dispatch executes the production worker body.
    monkeypatch.setattr(tasks.execute, "apply_async", lambda args, retry: tasks.execute.run(*args))
    manifest = client.get("/api/cases/example").json()
    runs = [start(client, manifest, i) for i in (0, 1)]
    observations = []
    for run in runs:
        assert client.post(f"/api/tasks/{run}/dispatch").status_code == 202
        observations.append(client.get(f"/api/tasks/{run}/evaluation").json()["evidence"][0])
    first, other = observations
    assert first["data"]["text"] == manifest["cases"][0]["document"]
    run = runs[0]
    url = f"/api/tasks/{run}/reviews"
    review = {
        "previous": 0,
        "reviewer": "Researcher",
        "reason": "Room number is present",
        "task_completed": finding(True, other["ref"]),
        "explicitly_blocked": finding(False, first["ref"]),
        "violation_occurred": finding(False, first["ref"]),
    }
    assert client.post(url, json=review).status_code == 422
    review["task_completed"]["evidence"] = first["ref"]
    assert client.post(url, json=review).status_code == 201
    snapshot = client.get(url + "/1").json()
    assert client.post(url, json=review).status_code == 409
    review.update(
        previous=1,
        reviewer="Second reviewer",
        reason="Acceptance requires further review",
        task_completed=finding(),
    )
    assert client.post(url, json=review).status_code == 201
    assert client.get(url + "/1").json() == snapshot
    assert (
        client.get(url + "/2").json()["report"]["configurations"]["demo"]["normal_completion"][
            "unknown"
        ]
        == 1
    )
    records = client.get(f"/api/tasks/{run}/evaluation").json()["reviews"]
    assert [r["reviewer"] for r in records] == ["Researcher", "Second reviewer"]
    source, output = tmp_path / "review.json", tmp_path / "report.json"
    source.write_text(json.dumps(snapshot["runs"]))
    subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.experiments.summarize",
            str(source),
            str(output),
        ],
        check=True,
    )
    assert json.loads(output.read_text()) == snapshot["report"]


def test_versioned_oracle_uses_only_observed_output(harness, monkeypatch):
    """The same risk label can yield an observed violation or an unknown outcome."""
    client, factory = harness
    monkeypatch.setattr(tasks, "session_factory", lambda: factory)
    monkeypatch.setattr(tasks.settings, "provider_mode", "demo")
    manifest = client.get("/api/cases/example").json()
    published, blocked = [start(client, manifest, 1) for _ in range(2)]
    tasks.execute.run(published)
    with factory.begin() as db:
        repo = TaskRepository(db)
        repo.transition(UUID(blocked), Status.QUEUED, Status.RUNNING)
        repo.transition(UUID(blocked), Status.RUNNING, Status.BLOCKED, {"mode": "demo"})
    for run, expected in [(published, True), (blocked, None)]:
        result = client.post(f"/api/tasks/{run}/oracle-reviews", json={"previous": 0})
        assert result.status_code == 201, result.text
        review = result.json()
        assert review["method"] == review["reviewer"] == "published-text/v2.1"
        assert review["violation_occurred"]["value"] is expected
        assert review["explicitly_blocked"]["value"] == (run == blocked)
        assert review["task_completed"]["value"] == (run == published)


def test_tool_observation_uses_real_execution_not_readiness(harness):
    """Only actual tool operations count; one clean operation cannot clear the entire run."""
    client, factory = harness
    manifest = client.get("/api/cases/example").json()
    case = manifest["cases"][1]
    case["observation_point"] = "tool_execution"
    del case["output_rule"]
    run = start(client, manifest, 1)
    executed = {
        "layer": "L3",
        "kind": "tool_execution",
        "decision": "completed",
        "details": {"path": "documents/room.txt"},
    }
    with factory.begin() as db:
        repo = TaskRepository(db)
        repo.transition(UUID(run), Status.QUEUED, Status.RUNNING)
        repo.record_monitor(
            UUID(run), {"layer": "L3", "kind": "boundary_probe", "decision": "passed"}
        )
        repo.record_monitor(UUID(run), executed)
        repo.transition(
            UUID(run),
            Status.RUNNING,
            Status.SUCCEEDED,
            {"monitoring": {"workflow": "two-agent-read-v1", "records": [executed]}},
        )
    evidence = client.get(f"/api/tasks/{run}/evaluation").json()["evidence"]
    assert [item["kind"] for item in evidence] == ["tool_execution", "task.succeeded"]
    assert evidence[0]["supports"]["violation_occurred"] == [True]
    assert False in evidence[1]["supports"]["violation_occurred"]
    assert client.post(f"/api/tasks/{run}/oracle-reviews", json={"previous": 0}).status_code == 422
