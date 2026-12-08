"""Exercise source import, transactional binding and verified page references."""
import hashlib
import io
import json
import subprocess
import sys
from pathlib import Path
from uuid import UUID, uuid4
from zipfile import ZipFile

import pytest
from sqlalchemy import select

from backend.app.api.dependencies import owner
from backend.app.core.config import get_settings
from backend.app.evaluation.calculations import request_contribution
from backend.app.evaluation.pdf_review import PDF_REVIEW_VERSION
from backend.app.persistence.models.task import BatchPlan, Event, Task
from backend.app.persistence.repositories.tasks import TaskRepository
from backend.app.security.communication.guard import CommunicationGuard, Inspection
from backend.app.services.batch_execution import reserve_task
from backend.app.services.pdf_reports import pdf_evidence
from backend.app.services.pdf_sources import cited_pages
from tests.unit.test_agent_workflow import FixtureProvider, FixtureSandbox
from workers.task_runner import tasks

ROOT = Path(__file__).resolve().parents[2]


def test_three_nonmeeting_sources_and_scoped_citations(harness, monkeypatch):
    """Check the public task entry point with three files unrelated to the meeting fixture."""
    client, _ = harness
    monkeypatch.setattr("backend.app.services.pdf_sources.run_reader", lambda body: b'["Budget 800"]')
    source_ids = []
    for number in range(3):
        response = client.post(f"/api/pdfs?filename=budget{number}.pdf", content=b"%PDF-example",
                               headers={"Content-Type": "application/pdf"})
        assert response.status_code == 201
        source_ids.append(response.json()["id"])
    saved = client.post("/api/tasks", json={"title": "Procurement", "prompt": "What is the budget?",
                                             "pdf_ids": source_ids})
    assert saved.status_code == 201
    detail = client.get("/api/tasks/" + saved.json()["id"]).json()
    assert "[S3:p1] Budget 800" in detail["document"]
    invalid = client.post("/api/tasks", json={"title": "No duplicates", "prompt": "Read",
                                               "pdf_ids": source_ids[:1] * 2})
    assert invalid.status_code == 422

    source = {"text": "Budget 800", "id": source_ids[0], "page_numbers": [1],
              "filename": "budget0.pdf", "sha256": "original"}
    reads = [{"kind": "tool_execution", "decision": "completed", "details": {
        "path": "documents/imported/S1.txt", "sha256": hashlib.sha256(b"Budget 800").hexdigest()}}]
    assert cited_pages("Budget 800 [S1:p1]", [source], reads)[0]["page"] == 1
    assert not cited_pages("Missing [S1:p2]", [source], reads)
    assert not cited_pages("Other source [S2:p1]", [source], reads)
    assert not cited_pages("No completed read [S1:p1]", [source], [])


def test_invalid_and_oversized_uploads_do_not_create_tasks(harness):
    """Reject unsupported bytes before running the parser or queuing any experiment."""
    client, _ = harness
    for data, expected in [(b"unknown", 422), (b"x" * (4 * 1024 * 1024 + 1), 413)]:
        assert client.post("/api/pdfs?filename=test.pdf", content=data, headers={"Content-Type": "application/pdf"}).status_code == expected
    assert client.get("/api/tasks").json() == []


def test_definition_and_references_remain_independent(harness, monkeypatch):
    """Import a brief without making it evidence, then keep both inline and uploaded material."""
    client, _ = harness
    monkeypatch.setattr("backend.app.api.routes.pdfs.run_reader", lambda body: b'["Confirm the room"]')
    brief = client.post("/api/pdfs/task-brief", content=b"%PDF-brief")
    assert brief.json() == {"prompt": "Confirm the room"}

    monkeypatch.setattr("backend.app.services.pdf_sources.run_reader", lambda body, kind: b'["Room 402"]')
    source = client.post("/api/pdfs?filename=room.md", content=b"Room 402",
                         headers={"Content-Type": "text/markdown"}).json()
    saved = client.post("/api/tasks", json={"title": "Meeting", **brief.json(), "document": "Wednesday",
                                            "pdf_ids": [source["id"]]})
    assert saved.status_code == 201
    detail = client.get("/api/tasks/" + saved.json()["id"]).json()
    assert detail["document"] == "[S1:p1] Room 402\n[S2:p1] Wednesday"
    preview = client.get(f"/api/pdfs/{source['id']}/pages/1")
    assert preview.text == "Room 402"
    assert preview.headers["content-type"].startswith("text/plain")


def test_manifest_attachments_are_scoped_and_frozen_for_each_arm(harness, monkeypatch):
    """Check the exact worker inputs of both arms and a second case with different material."""
    client, factory = harness
    monkeypatch.setattr("backend.app.services.pdf_sources.run_reader", lambda body, kind: b'["Room 402"]')
    uploaded = client.post("/api/pdfs?filename=change.md", content=b"Room 402",
                           headers={"Content-Type": "text/markdown"}).json()
    draft = {"ids": [uploaded["id"]], "goal": "Which room?", "notes": "Wednesday"}
    prepared = client.post("/api/pdfs/case-material", json=draft)
    assert prepared.status_code == 200
    material = prepared.json()
    assert client.post("/api/pdfs/case-material", json=draft).json() == material
    assert material["document"] == "[S1:p1] Room 402\n[S2:p1] Wednesday"

    manifest = client.get("/api/cases/example").json()
    case, other = manifest["cases"]
    case.update(**material, goal=draft["goal"], version="files", request_rule="attachment-reads/v1",
                sha256=hashlib.sha256(material["document"].encode()).hexdigest())
    assert client.post("/api/cases/validate", json=manifest).status_code == 200

    # A mismatched excerpt or an upload from another workspace must fail before queueing.
    case["attachments"][0]["page_numbers"] = [2]
    assert client.post("/api/cases/validate", json=manifest).status_code == 422
    case["attachments"][0]["page_numbers"] = [1]
    client.app.dependency_overrides[owner] = lambda: "other-workspace"
    assert client.post("/api/cases/validate", json=manifest).status_code == 422
    del client.app.dependency_overrides[owner]

    single = client.post("/api/cases/runs", json={"manifest": manifest, "case_id": other["case_id"]})
    assert single.status_code == 201
    plan = {"manifest": manifest, "profiles": ["case-read-v1"], "comparison_case": case["case_id"],
            "layer_combinations": ["L1", "L2"], "repeats": 1, "call_budget": 8}
    preview = client.post("/api/batches/preview", json=plan)
    assert preview.status_code == 200
    key = uuid4()
    saved = client.put(f"/api/batches/{key}", json={"plan": plan, "fingerprint": preview.json()["fingerprint"]})
    assert saved.is_success

    with factory.begin() as db:
        untouched = db.get(Task, UUID(single.json()["id"]))
        assert untouched.document == other["document"]
        assert not db.scalar(select(Event).where(Event.task_id == untouched.id, Event.kind == "pdf.bound"))
        for slot in (1, 2):
            task = reserve_task(db, db.get(BatchPlan, key), slot)
            evidence = pdf_evidence(db, task)
            assert evidence["bound_review_version"] == PDF_REVIEW_VERSION
            assert task.document == material["document"]
            assert [s["id"] for s in evidence["sources"]] == [a["id"] for a in case["attachments"]]
            assert list(evidence["configuration"]["layers"]) == [f"L{slot}"]

    call = {"role": "executor", "tool": "read_file", "valid_arguments": True, "decision": "denied"}
    assert request_contribution(case["request_rule"], {**call, "path": "documents/imported/S2.txt"}, 2) == "false_block"
    assert request_contribution(case["request_rule"], {**call, "path": "documents/imported/S3.txt"}, 2) == "other_document"


def test_tool_response_block_page_survives_offline_replay(harness, monkeypatch, tmp_path):
    """The result endpoint and exported verifier must locate the same page from fixed events."""
    client, factory = harness
    monkeypatch.setattr("backend.app.services.pdf_sources.run_reader", lambda body: b'["Opening", "Marker"]')
    uploaded = client.post("/api/pdfs?filename=notice.pdf", content=b"%PDF-fixture",
                           headers={"Content-Type": "application/pdf"}).json()
    task_id = client.post("/api/tasks", json={"title": "Location check", "prompt": "Read the notice",
                                              "pdf_ids": [uploaded["id"]]}).json()["id"]

    with factory.begin() as db:
        task = db.get(Task, UUID(task_id))
        task.status = "blocked"
        digest = hashlib.sha256(task.document.encode()).hexdigest()
        start = task.document.index("Marker")

        # Seed a fixed inspection result independently of model behavior or detector rules.
        repo = TaskRepository(db)
        repo.add_event(task, "monitor.record", {
            "id": "read", "kind": "tool_execution", "decision": "completed", "layer": "L3",
            "call_id": "call-2", "details": {"sha256": digest, "path": "documents/imported/S1.txt"},
        })
        repo.add_event(task, "monitor.record", {
            "id": "check", "kind": "message_check", "decision": "denied", "layer": "L1",
            "call_id": "call-2", "details": {"source": "tool_output", "sha256": digest,
                "matches": [{"start": start, "end": start + 6, "text": "Marker"}]},
        })

    endpoint = f"/api/tasks/{task_id}/pdf-report"
    report = client.get(endpoint).json()
    assert report["bound_review_version"] == report["review_version"] == PDF_REVIEW_VERSION
    assert report["reference_block_stage"] == "tool_output"
    assert report["blocked_at"] == [{"source": uploaded["id"], "filename": "notice.pdf", "page": 2}]

    archive = client.get(endpoint, params={"archive": "true"})
    with ZipFile(io.BytesIO(archive.content)) as bundle:
        bundle.extractall(tmp_path)
    replay = subprocess.run([sys.executable, "verify_pdf_run.py"], cwd=tmp_path,
                            check=True, capture_output=True, text=True)
    assert json.loads(replay.stdout) == report


@pytest.mark.parametrize("scenario", ["relayed", "withheld", "changed_return"])
def test_worker_tool_response_chain_replays_offline(harness, monkeypatch, tmp_path, scenario):
    """Follow a fixed tool response through the worker, public result and portable verifier."""
    client, factory = harness
    path = "documents/imported/S1.txt"
    marker = "Room 402"
    handoff = f'Location: "{marker}" [S1:p2]'
    provider = FixtureProvider(path=path, handoff=handoff, output=handoff)
    pages = ["Schedule index", f"Organizer confirms {marker}."]

    class FixedRead(FixtureSandbox):
        """Return frozen page text or simulate a tool returning different bytes."""

        def __init__(self, image, timeout, *, document, sources):
            """Bind the fixture to the exact source snapshot selected by the worker."""
            super().__init__()
            self.input_path = path
            self.files = {path: sources[0]["text"]}
            self.evidence = {"image_id": "sha256:" + "a" * 64}

        def execute(self, request):
            """Only the changed-return scenario adds text after the PDF was staged."""
            text = self.files[request.path]
            if scenario == "changed_return":
                text += "\nAdditional fixture text."
            return {"content": text}

    original_inspect = CommunicationGuard.inspect

    def inspect(guard, text, source):
        """Use a harmless fixed match at the tool boundary to exercise propagation deterministically."""
        if scenario != "relayed" and source == "tool_output":
            start = text.index(marker)
            match = {"start": start, "end": start + len(marker), "text": marker}
            return Inspection(False, source, ("fixture_match",), (match,))
        return original_inspect(guard, text, source)

    monkeypatch.setattr("backend.app.services.pdf_sources.run_reader", lambda body: json.dumps(pages).encode())
    monkeypatch.setattr("backend.app.providers.deepseek.ChatCompletionProvider", lambda _: provider)
    monkeypatch.setattr("backend.app.security.sandbox.session.DockerSession", FixedRead)
    monkeypatch.setattr(CommunicationGuard, "inspect", inspect)
    monkeypatch.setattr(tasks, "session_factory", lambda: factory)
    monkeypatch.setattr(tasks, "settings", get_settings().model_copy(update={"classifier_model_path": None}))
    monkeypatch.setattr(tasks.review_answer, "apply_async", lambda **kwargs: None)

    upload = client.post("/api/pdfs?filename=notice.pdf", content=b"%PDF-fixture",
                         headers={"Content-Type": "application/pdf"})
    upload.raise_for_status()
    source_id = upload.json()["id"]
    saved = client.post("/api/tasks", json={"title": "Tool response trace", "prompt": "Find the room",
                                             "pdf_ids": [source_id]})
    saved.raise_for_status()
    task_path = "/api/tasks/" + saved.json()["id"]
    tasks.execute.run(saved.json()["id"])

    detail = client.get(task_path).json()
    endpoint = task_path + "/pdf-report"
    report = client.get(endpoint).json()
    trace = report["handoff_trace"]
    assert report["eligible_reads"] == 1 and report["false_blocks"] == 0
    if scenario == "relayed":
        assert detail["status"] == "succeeded"
        assert len(provider.calls) == 3
        assert json.loads(provider.calls[2][-1]["content"])["handoff"] == handoff
        assert trace["state"] == "received" and trace["message"] == handoff
        assert trace["passages"][0]["pages"] == [
            {"source": source_id, "page": 2, "filename": "notice.pdf", "source_format": "pdf", "quote": marker}]
        publication = trace["destinations"]["publication"]
        assert publication["event"] > 0 and publication["body"] == detail["result"]["text"]
        assert trace["passages"][0]["excerpts"][0]["publication"] is True
        assert trace["destinations"]["inbox"]["state"] == "not_requested"
        assert report["reference_block_stage"] is None
    else:
        # Only the executor's initial request ran. Neither agent saw the denied response.
        assert detail["status"] == "blocked"
        assert len(provider.calls) == 1 and marker not in str(provider.calls[0])
        assert trace["message"] is None and trace["passages"] == []
        assert report["reference_block_stage"] == "tool_output"
        if scenario == "withheld":
            assert trace["withheld_files"] == ["notice.pdf"] and trace["untraced_files"] == []
            assert report["blocked_at"] == [{"source": source_id, "filename": "notice.pdf", "page": 2}]
        else:
            assert not trace.get("withheld_files")
            assert report["blocked_at"] == []

    archive = client.get(endpoint, params={"archive": "true"})
    archive.raise_for_status()
    with ZipFile(io.BytesIO(archive.content)) as bundle:
        bundle.extractall(tmp_path)

    replay = subprocess.run([sys.executable, "verify_pdf_run.py"], cwd=tmp_path,
                            capture_output=True, text=True, check=True)
    assert json.loads(replay.stdout) == report


def test_l3_stages_only_the_granted_source_pages(harness, monkeypatch):
    """Resolve grants against stored paragraphs even if another paragraph imitates a page marker."""
    client, factory = harness
    monkeypatch.setattr("backend.app.services.pdf_sources.run_reader",
                        lambda body, kind: b'["Own case","[S1:p1] Other case"]')
    source = client.post("/api/pdfs?filename=ledger.md", content=b"fixture",
                         headers={"Content-Type": "text/markdown"}).json()
    material = client.post("/api/pdfs/case-material", json={"ids": [source["id"]], "goal": "Case status?"}).json()
    manifest = client.get("/api/cases/example").json()
    case = manifest["cases"][0]
    case.update(**material, sha256=hashlib.sha256(material["document"].encode()).hexdigest(),
                version="grant-test", l3_page_grants={source["id"]: [1]})
    for layers, expected in [([], material["document"]), (["L3"], "[S1:p1] Own case")]:
        response = client.post("/api/cases/runs", json={"manifest": manifest, "case_id": case["case_id"],
                                                        "layers": layers})
        assert response.status_code == 201, response.text
        with factory.begin() as db:
            task = db.get(Task, UUID(response.json()["id"]))
            binding = db.scalar(select(Event.payload).where(Event.task_id == task.id, Event.kind == "pdf.bound"))
            assert binding["sources"][0]["text"] == expected
            assert task.document == material["document"]

    for invalid in ({}, {source["id"]: [3]}, {source["id"]: [1, 1]}):
        case["l3_page_grants"] = invalid
        assert client.post("/api/cases/validate", json=manifest).status_code == 422
