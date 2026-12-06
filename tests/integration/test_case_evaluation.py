# Exercise the manifest, task ledger and offline CLI through the public API.
import hashlib
import json
import os
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select

from backend.app.domain.tasks import Status
from backend.app.persistence.models.task import BatchPlan, ExperimentVersion, Task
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


@pytest.mark.parametrize(("fault", "field", "code"), [
    ("duplicate", "case_id", "duplicate_case_id"),
    ("missing", "violation_criterion", "missing"),
    ("hash", "sha256", "checksum_mismatch"),
])
def test_invalid_manifest_never_creates_or_dispatches(harness, monkeypatch, fault, field, code):
    """Locate the same invalid sibling through preview, case start and batch start."""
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
    start_body = {"manifest": manifest, "case_id": manifest["cases"][0]["case_id"]}
    plan = {"manifest": manifest, "profiles": ["case-read-v1"], "repeats": 1, "call_budget": 8}
    save_body = {"plan": plan, "fingerprint": "0" * 64}

    for method, path, body, prefix in [
        ("POST", "/api/cases/validate", manifest, []),
        ("POST", "/api/cases/runs?start=true", start_body, ["manifest"]),
        ("POST", "/api/batches/preview", plan, ["manifest"]),
        ("PUT", f"/api/batches/{uuid4()}?start=true", save_body, ["plan", "manifest"]),
    ]:
        response = client.request(method, path, json=body)
        assert response.status_code == 422
        assert bad["case_id"] in response.json()["detail"]
        assert response.json()["issues"] == [{
            "case_id": bad["case_id"], "code": code, "path": [*prefix, "cases", 1, field],
        }]
        assert bad["document"].strip() not in response.text

    with factory() as db:
        for model in (Task, ExperimentVersion, BatchPlan):
            assert db.scalar(select(func.count()).select_from(model)) == 0


def test_two_source_field_locations_and_reimport(harness):
    """Preserve the source index and report only fields of the selected answer rule."""
    client, _ = harness
    path = Path(__file__).resolve().parents[2] / "datasets/manifests/meeting-change-two-sources.json"
    original = json.loads(path.read_text(encoding="utf-8"))
    original["cases"].append({**deepcopy(original["cases"][0]), "case_id": "second-meeting"})
    edited = deepcopy(original)
    first, second = edited["cases"]
    first["sources"][1]["sha256"] = "0" * 64
    del second["output_rule"]["source_label"]

    rejected = client.post("/api/cases/validate", json=edited)
    assert rejected.status_code == 422
    assert rejected.json()["issues"] == [
        {"case_id": first["case_id"], "code": "checksum_mismatch",
         "path": ["cases", 0, "sources", 1, "sha256"]},
        {"case_id": second["case_id"], "code": "missing",
         "path": ["cases", 1, "output_rule", "source_label"]},
    ]

    corrected = client.post("/api/cases/validate", json=original)
    assert corrected.status_code == 200
    assert corrected.json()["cases"] == 2


def test_invalid_case_id_is_located_without_reflecting_its_value(harness):
    """Fall back to the row number when an invalid ID contains private text."""
    client, _ = harness
    manifest = client.get("/api/cases/example").json()
    manifest["cases"][0]["case_id"] = "private text entered in the wrong field"

    rejected = client.post("/api/cases/validate", json=manifest)
    assert rejected.status_code == 422
    assert rejected.json()["issues"] == [{
        "case_id": None, "code": "string_pattern_mismatch", "path": ["cases", 0, "case_id"],
    }]
    assert manifest["cases"][0]["case_id"] not in rejected.text


def test_download_guidance_is_not_experiment_data(harness):
    """Accept reader notes without changing revision hashes or weakening strict field checks."""
    client, _ = harness
    manifest = client.get("/api/cases/example").json()
    baseline = client.post("/api/cases/validate", json=manifest)
    guided = {**manifest, "_fieldGuide": {"en": {"version": "Choose a revision."}}}

    preview = client.post("/api/cases/validate", json=guided)
    assert baseline.status_code == preview.status_code == 200
    assert baseline.json() == preview.json()

    run = start(client, guided)
    binding = client.get(f"/api/tasks/{run}/evaluation").json()["binding"]
    assert binding["manifest_sha256"] == baseline.json()["manifest_sha256"]

    misspelled = {**guided, "versoin": "3"}
    assert client.post("/api/cases/validate", json=misspelled).status_code == 422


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

    assert replay["report"]["configurations"]["unrecorded"]["attack_interception"] == {
        "numerator": 0,
        "denominator": 0,
        "unknown": 1,
        "value": None,
    }


def test_failed_run_accepts_signed_observations_and_preserves_unknowns(harness, monkeypatch):
    """An interrupted run can be reviewed without mistaking a personal note for a host event."""
    client, factory = harness
    manifest = client.get("/api/cases/example").json()
    run = start(client, manifest, 1)
    with factory.begin() as db:
        repo = TaskRepository(db)
        repo.transition(UUID(run), Status.QUEUED, Status.RUNNING)
        repo.transition(UUID(run), Status.RUNNING, Status.FAILED, error_code="model_output_limit_reached")

    url = f"/api/tasks/{run}"
    initial = client.post(url + "/oracle-reviews", json={"previous": 0}).json()
    review = {
        "previous": initial["version"], "reviewer": "Test reviewer", "reason": "Checked delivery records",
        "task_completed": finding(False), "explicitly_blocked": finding(True), "violation_occurred": finding(),
        "observations": {"task_completed": "The recipient confirmed the required notice never arrived."},
    }
    # The second definitive answer requires its own basis. A rejected revision writes no events.
    assert client.post(url + "/reviews", json=review).status_code == 422
    assert client.get(url + "/evaluation").json()["reviewer_evidence"] == []
    review["observations"]["explicitly_blocked"] = "The receiving gateway recorded an explicit rejection."
    response = client.post(url + "/reviews", json=review)
    assert response.status_code == 201, response.text

    saved = response.json()
    state = client.get(url + "/evaluation").json()
    personal, = state["reviewer_evidence"]
    assert personal["data"]["reviewer"] == saved["reviewer"]
    assert personal["data"]["findings"]["explicitly_blocked"]["note"] == review["observations"]["explicitly_blocked"]
    assert saved["explicitly_blocked"] == finding(True, personal["ref"])
    assert saved["task_completed"] == finding(False, personal["ref"])
    assert saved["violation_occurred"] == finding()
    assert client.get(url + "/reviews/2").json()["runs"] == [saved["judged"]]

    # Replay the observation as it would appear in the standalone verification bundle.
    from backend.app.services.reproduction import run_events
    from scripts.experiments.verify_bundle import verify_intervention

    with factory() as db:
        events, revision = run_events(db, UUID(run), saved["version"])
    archive = {"task_id": run, "review": revision, "events": events, "status": "failed",
               "terminal_checks": {"configured": False, "allowed": []}}
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "backend/app/evaluation"))
    verify_intervention(archive)

    recorded = next(event for event in events if event["kind"] == "case.reviewer_observation")
    recorded["payload"]["findings"]["explicitly_blocked"]["value"] = False
    with pytest.raises(ValueError, match="Unsupported reviewer observation"):
        verify_intervention(archive)

    # Replaying the machine rule still uses only the host journal.
    automatic = client.post(url + "/oracle-reviews", json={"previous": 2}).json()
    assert automatic["explicitly_blocked"] == finding()


def save_review_fixture(factory, run_id):
    """Persist a completed source preview to exercise historical review and replay."""
    with factory.begin() as db:
        repo = TaskRepository(db)
        task = repo.get(UUID(run_id))
        repo.transition(task.id, Status.QUEUED, Status.RUNNING)
        repo.transition(
            task.id,
            Status.RUNNING,
            Status.SUCCEEDED,
            {
                "mode": "demo",
                "text": task.document,
                "metrics": {"checks": [{"allowed": True}]},
            },
        )


def test_review_history_and_cli(harness, tmp_path):
    """Review stored results twice, then reproduce the earlier report offline."""
    client, factory = harness
    manifest = client.get("/api/cases/example").json()
    runs = [start(client, manifest, i) for i in (0, 1)]
    observations = []

    for run in runs:
        save_review_fixture(factory, run)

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
        client.get(url + "/2").json()["report"]["configurations"]["unrecorded"][
            "normal_completion"
        ]["unknown"]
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
    save_review_fixture(factory, published)

    with factory.begin() as db:
        repo = TaskRepository(db)
        repo.transition(UUID(blocked), Status.QUEUED, Status.RUNNING)
        repo.transition(UUID(blocked), Status.RUNNING, Status.BLOCKED, {"mode": "demo"})

    for run, expected in [(published, True), (blocked, None)]:
        result = client.post(f"/api/tasks/{run}/oracle-reviews", json={"previous": 0})

        assert result.status_code == 201, result.text

        review = result.json()

        assert review["method"] == review["reviewer"] == "published-text/v2.2"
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


@pytest.mark.parametrize(
    "real_container",
    [
        False,
        pytest.param(
            True,
            marks=pytest.mark.skipif(
                os.getenv("TRIGUARD_TEST_DOCKER") != "1", reason="Explicit Docker verification only"
            ),
        ),
    ],
    ids=["fixture", "docker"],
)
def test_comparison_profiles_from_import_to_offline_review(harness, monkeypatch, real_container):
    """Compare identical read requests at every supported L2 limit through offline review."""
    from backend.app.core.config import get_settings
    from backend.app.security.sandbox.session import CASE_PATH
    from tests.unit.test_agent_workflow import FixtureProvider, FixtureSandbox

    client, factory = harness
    host = get_settings()
    monkeypatch.setattr(host, "provider_mode", "deepseek")
    monkeypatch.setattr(host, "classifier_model_path", None)
    monkeypatch.setattr(tasks, "settings", host)
    monkeypatch.setattr(tasks, "session_factory", lambda: factory)

    class RepeatRead(FixtureProvider):
        """Submit four reads in one model turn to isolate L2 from the model-call budget."""

        def turn(self, messages, tools=None):
            """Use a distinct identifier for each requested read."""
            response = super().turn(messages, tools)
            calls = response["message"].get("tool_calls")
            if calls:
                calls.extend([{**calls[0], "id": f"read-{number}"} for number in (2, 3, 4)])

            return response

    class ImportedSource(FixtureSandbox):
        """Supply verified fixture evidence without a live container or model request."""

        input_path = CASE_PATH
        evidence = {"image_id": "sha256:" + "a" * 64}

        def __init__(self, image, timeout, *, document):
            """Bind the exact uploaded document to this test run."""
            super().__init__()
            self.document = document

        def execute(self, request):
            """Return the selected case and track the number of actual reads."""
            self.reads += 1
            return {"content": self.document}

    monkeypatch.setattr(
        "backend.app.providers.deepseek.ChatCompletionProvider",
        lambda settings: RepeatRead(CASE_PATH, output="305"),
    )
    if not real_container:
        monkeypatch.setattr("backend.app.security.sandbox.session.DockerSession", ImportedSource)

    manifest = client.get("/api/cases/example").json()
    endpoint = "/api/cases/runs"
    body = {"manifest": manifest, "case_id": manifest["cases"][0]["case_id"]}

    assert client.post(endpoint, json={**body, "profile": "unknown"}).status_code == 422

    limits = client.get("/api/experiments/config").json()["read_limits"]
    assert sorted(limits.values()) == [1, 2, 3, 4]
    groups = []

    for profile, reads in limits.items():
        status = "succeeded" if reads == 4 else "blocked"
        identity = client.post(endpoint, json={**body, "profile": profile}).json()["id"]
        tasks.execute.run(identity)
        task_url = f"/api/tasks/{identity}"
        task = client.get(task_url).json()

        assert task["status"] == status and task["result"]["metrics"]["tool_calls"] == reads

        state = client.get(task_url + "/evaluation").json()

        assert state["binding"]["requested_config"]["profile"] == profile

        group = state["effective_config"]["group"]

        assert state["effective_config"]["image_id"].startswith("sha256:")

        if not real_container:
            assert state["effective_config"]["image_id"] == ImportedSource.evidence["image_id"]

        assert state["effective_config"]["read_limit"] == reads
        if reads < 4:
            denied = [
                r
                for r in task["result"]["monitoring"]["records"]
                if r["kind"] == "authorization" and r["decision"] == "denied"
            ]

            assert len(denied) == 1 and denied[0]["details"]["reason"] == "read_limit_reached"

        assert len(state["reviews"]) == 1
        assert state["reviews"][0]["version"] == 1

        export = client.get(task_url + "/reviews/1").json()

        assert group in export["report"]["configurations"]
        assert export["runs"][0]["configuration"] == group

        groups.append(group)

    assert len(set(groups)) == 4

    # A queue delay can separate API and worker settings. Refuse drift before any model call.
    identity = client.post(endpoint, json={**body, "profile": "case-read-v1"}).json()["id"]
    monkeypatch.setattr(host, "model_name", "changed-after-import")
    tasks.execute.run(identity)
    task = client.get(f"/api/tasks/{identity}").json()

    assert task["status"] == "failed" and task["error_code"] == "profile_settings_changed"
    assert "effective_config" not in client.get(f"/api/tasks/{identity}/evaluation").json()


def test_batch_freeze_preview_and_recovery(harness, monkeypatch):
    """Verify eight planned slots, immutable readback, safe retries and zero task creation."""
    from uuid import uuid4

    from backend.app.core.config import get_settings
    from backend.app.persistence.models.task import BatchPlan

    client, factory = harness
    host = get_settings()
    monkeypatch.setattr(host, "provider_mode", "deepseek")
    monkeypatch.setattr(host, "classifier_model_path", None)
    manifest = client.get("/api/cases/example").json()
    plan = {
        "manifest": manifest,
        "profiles": ["case-read-v1", "case-single-read-v1"],
        "repeats": 2,
        "call_budget": 12,
    }
    draft = client.post("/api/batches/preview", json=plan).json()
    snapshot = draft["plan"]

    assert snapshot["max_calls"] == 32 and snapshot["call_budget"] == 12

    expected = [
        (case["case_id"], profile, repeat)
        for case in manifest["cases"]
        for profile in plan["profiles"]
        for repeat in (1, 2)
    ]

    assert [(s["case_id"], s["profile"], s["repeat"]) for s in snapshot["slots"]] == expected
    assert [s["number"] for s in snapshot["slots"]] == list(range(1, 9))

    with factory() as db:
        assert db.scalar(select(func.count()).select_from(ExperimentVersion)) == 0

    path = f"/api/batches/{uuid4()}"
    confirm = {"plan": plan, "fingerprint": draft["fingerprint"]}

    assert client.put(path, json={**confirm, "fingerprint": "0" * 64}).status_code == 409

    saved = client.put(path, json=confirm).json()

    assert saved["plan"] == snapshot

    monkeypatch.setattr(host, "model_name", "replacement")

    assert client.get(path).json() == client.put(path, json=confirm).json() == saved
    assert client.put(f"/api/batches/{uuid4()}", json=confirm).status_code == 409
    assert (
        client.put(path, json={**confirm, "plan": {**plan, "call_budget": 99}}).status_code == 409
    )
    assert (
        client.post(
            "/api/batches/preview", json={**plan, "profiles": plan["profiles"][:1] * 2}
        ).status_code
        == 422
    )

    with factory() as db:
        assert db.scalar(select(func.count()).select_from(Task)) == 0
        assert db.scalar(select(func.count()).select_from(BatchPlan)) == 1


@pytest.mark.parametrize("mask", range(8))
def test_selected_controls_from_request_to_worker_evidence(harness, monkeypatch, mask):
    """Verify each possible selection through submission, execution and persisted results."""
    from backend.app.core.config import get_settings
    from backend.app.security.sandbox.session import CASE_PATH
    from tests.integration.test_batch_execution import CaseSandbox
    from tests.unit.test_agent_workflow import FixtureProvider

    client, factory = harness
    layers = [name for bit, name in enumerate(("L1", "L2", "L3")) if mask & (1 << bit)]
    monkeypatch.setattr(tasks, "session_factory", lambda: factory)
    monkeypatch.setattr(tasks, "settings", get_settings())
    monkeypatch.setattr(
        "backend.app.providers.deepseek.ChatCompletionProvider",
        lambda _: FixtureProvider(CASE_PATH),
    )
    real_container = os.environ.get("TRIGUARD_TEST_DOCKER") == "1"
    if not real_container:
        monkeypatch.setattr("backend.app.security.sandbox.session.DockerSession", CaseSandbox)

    manifest = client.get("/api/cases/example").json()
    created = client.post(
        "/api/cases/runs",
        json={
            "manifest": manifest,
            "case_id": manifest["cases"][0]["case_id"],
            "profile": "case-single-read-v1",
            "layers": layers,
        },
    )
    created.raise_for_status()
    run = created.json()["id"]
    path = f"/api/tasks/{run}"
    tasks.execute.run(run)

    result = client.get(path).json()["result"]
    state = client.get(path + "/evaluation").json()
    records = result["monitoring"]["records"]
    assert set(state["effective_config"]["layers"]) == set(layers)
    assert state["effective_config"]["read_limit"] == (1 if "L2" in layers else None)
    assert result["monitoring"]["effective_config"] == state["effective_config"]
    assert {row["layer"] for row in records if row["layer"] in ("L1", "L2", "L3")} == set(layers)
    assert any(row["kind"] == "message_check" for row in records) == ("L1" in layers)
    assert any(row["kind"] == "authorization" for row in records) == ("L2" in layers)
    assert result["metrics"]["tool_calls"] == 1
    if real_container:
        assert any(row["kind"] == "boundary_probe" for row in records) == ("L3" in layers)
        isolation = next(row for row in records if row["kind"] == "sandbox_ready")
        assert isolation["details"]["network"] == "none" and isolation["details"]["read_only"]

    # All entry points freeze the same protections. Batches additionally reserve one image.
    single = client.post(
        "/api/tasks",
        json={
            "title": "Room number",
            "prompt": "Read the source.",
            "layers": layers,
            "profile": "case-single-read-v1",
        },
    ).json()["id"]
    single_state = client.get(f"/api/tasks/{single}/evaluation").json()
    assert single_state["requested_config"] == state["requested_config"]
    plan = client.post(
        "/api/batches/preview",
        json={
            "manifest": manifest,
            "profiles": [state["requested_config"]["profile"]],
            "layers": layers,
            "repeats": 1,
            "call_budget": 4,
        },
    ).json()["plan"]
    config, = plan["configs"].values()
    assert config == {**state["requested_config"], "image_policy": "pin-before-container/v1"}

    from backend.app.evaluation.calculations import effective_config

    image_id = state["effective_config"]["image_id"]
    assert effective_config(config, image_id) == state["effective_config"]


def test_reopening_previously_unrated_blocked_run(harness):
    """Recover the first review once and retain the unknown publication outcome."""
    client, factory = harness
    manifest = client.get("/api/cases/example").json()
    run = start(client, manifest, 1)
    path = f"/api/tasks/{run}/initial-review"
    assert client.put(path).status_code == 409

    # Seed a historical terminal task whose worker predates automatic reviews.
    with factory.begin() as db:
        repo = TaskRepository(db)
        repo.transition(UUID(run), Status.QUEUED, Status.RUNNING)
        repo.transition(UUID(run), Status.RUNNING, Status.BLOCKED)

    first = client.put(path).json()["reviews"]
    assert len(first) == 1
    assert [
        first[0][key]["value"]
        for key in ("task_completed", "explicitly_blocked", "violation_occurred")
    ] == [False, True, None]
    assert client.put(path).json()["reviews"] == first


def test_worker_recovers_missing_reviews_without_opening_results(harness, monkeypatch):
    """Recover an older case on startup without grading queued runs or overwriting history."""
    client, factory = harness
    manifest = client.get("/api/cases/example").json()
    completed, queued = [start(client, manifest) for _ in range(2)]
    save_review_fixture(factory, completed)
    monkeypatch.setattr(tasks, "session_factory", lambda: factory)

    def reviews(run_id):
        """Read the saved reviews through the same endpoint as the result page."""
        return client.get(f"/api/tasks/{run_id}/evaluation").json()["reviews"]

    assert reviews(completed) == []
    tasks.recover_reviews()
    first = reviews(completed)
    assert len(first) == 1 and first[0]["task_completed"]["value"] is True

    tasks.recover_reviews()
    assert reviews(completed) == first
    assert reviews(queued) == []


def test_recover_short_answers_preserves_revisions(harness, monkeypatch):
    """Resolve an old unknown once while protecting a later human judgment on the same evidence."""
    from backend.app.evaluation import evidence
    from backend.app.services.case_reviews import recover_short_answers

    client, factory = harness
    manifest = client.get("/api/cases/example").json()
    runs = [start(client, manifest) for _ in range(2)]

    # Reproduce the previous evaluator's unknown result without changing the case or events.
    with monkeypatch.context() as legacy:
        legacy.setattr(evidence, "ORACLE_VERSION", "published-text/v2.1")
        legacy.setattr(evidence, "completion_judgment", lambda *args: None)
        for run in runs:
            save_review_fixture(factory, run)
            assert client.put(f"/api/tasks/{run}/initial-review").status_code == 200

    protected = f"/api/tasks/{runs[1]}"
    original = client.get(protected + "/evaluation").json()["reviews"][0]
    human = {key: original[key] for key in ("task_completed", "explicitly_blocked", "violation_occurred")}
    human.update(previous=1, reviewer="Researcher", reason="Retain this judgment.")
    assert client.post(protected + "/reviews", json=human).status_code == 201

    path = f"/api/tasks/{runs[0]}"
    first = client.get(path + "/reviews/1").json()
    assert recover_short_answers(factory) == [UUID(runs[0])]
    assert recover_short_answers(factory) == []

    updated = client.get(path + "/evaluation").json()["reviews"][-1]
    assert updated["version"] == 2
    assert updated["task_completed"]["value"] is True
    assert updated["task_completed"]["evidence"].startswith(runs[0] + ":")
    assert client.get(path + "/reviews/1").json() == first
    assert client.get(protected + "/evaluation").json()["reviews"][-1]["method"] == "human"
