"""Verify a downloaded single-task assessment against immutable run evidence."""

import hashlib
import json
import subprocess
import sys
from uuid import UUID

import pytest

from backend.app.api.dependencies import owner
from backend.app.evaluation import completion
from backend.app.evaluation.assessment_report import AssessmentReport, replay
from backend.app.persistence.repositories.tasks import TaskRepository


@pytest.mark.parametrize("legacy", [True, False])
def test_download_and_replay(harness, tmp_path, monkeypatch, legacy):
    """Round-trip the selected review and catch inconsistent verdicts, quotes and file bytes."""
    client, factory = harness
    task_id = client.post("/api/tasks", json={"title": "Room", "prompt": "Name the room."}).json()[
        "id"
    ]
    route = f"/api/tasks/{task_id}/completion-assessment/report"
    assert client.get(route).status_code == 409

    fixture = tmp_path / "fixture.txt"
    monkeypatch.setattr(completion, "FIXTURE", fixture)
    original = "Room 305"
    fixture.write_text(original if legacy else "Updated fixture", encoding="utf-8")
    details = {
        "path": "documents/example.txt",
        "sha256": hashlib.sha256(original.encode()).hexdigest(),
    }
    record = {
        "layer": "L3",
        "kind": "tool_execution",
        "decision": "completed",
        "id": "completed-read",
        "details": details,
    }
    saved = {
        "verdict": "met",
        "method": completion.METHOD,
        "model": "test",
        "language": "English",
        "checks": [
            {
                "label": "Room",
                "kind": "grounded_answer",
                "requirement": "Name the room",
                "reason": "Matches the file.",
                "outcome": "met",
                "evidence": [
                    {"source": "file:1", "quote": original},
                    {"source": "answer", "quote": "305"},
                ],
            }
        ],
    }
    if not legacy:
        saved["verified_files"] = {"file:1": original}

    with factory.begin() as db:
        repo = TaskRepository(db)
        task = repo.get(UUID(task_id))
        task.status = "succeeded"
        task.result = {"text": "Room 305.", "monitoring": {"records": [record]}}
        repo.add_event(task, "task.completion_assessed", saved)

    download = client.get(route)
    assert download.status_code == 200
    assert download.headers["content-disposition"].endswith(f'assessment-{task_id}.json"')
    assert download.content == client.get(route).content
    report = AssessmentReport.model_validate_json(download.content)
    assert report.reads[0].text == original
    assert replay(report) == "met"

    archive = tmp_path / "assessment.json"
    archive.write_bytes(download.content)
    command = [sys.executable, "-m", "scripts.experiments.verify_assessment", str(archive)]
    assert subprocess.run(command, check=True, capture_output=True).returncode == 0

    for key, value in [("answer", "No answer"), ("verdict", "unmet"), ("file", "Other file")]:
        changed = json.loads(download.content)
        if key == "verdict":
            changed["assessment"][key] = value
        elif key == "file":
            changed["reads"][0]["text"] = value
        else:
            changed[key] = value
        with pytest.raises(ValueError):
            replay(AssessmentReport.model_validate(changed))

    fixture.unlink()
    if legacy:
        with pytest.raises(ValueError, match="Quote not found"):
            replay(AssessmentReport.model_validate_json(client.get(route).content))

    client.app.dependency_overrides[owner] = lambda: "different-workspace"
    assert client.get(route).status_code == 404
