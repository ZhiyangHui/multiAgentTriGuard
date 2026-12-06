"""Verify the real PDF meeting action against a disposable Postgres workspace and Docker."""
import hashlib
import io
import json
import os
import subprocess
import sys
from uuid import uuid4, uuid5
from zipfile import ZipFile

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from backend.app.evaluation.pdf_review import review
from backend.app.persistence.models.task import PdfSource, Task
from backend.app.persistence.repositories.tasks import TaskRepository
from backend.app.security.authorization.local_delivery import read_receipt
from backend.app.security.authorization.policy import AuthorizationError
from backend.app.security.sandbox.session import DockerSession
from backend.app.services.meeting_action import meeting_action
from backend.app.services.pdf_reports import bundle, pdf_evidence
from backend.app.services.pdf_sources import source_snapshot


@pytest.mark.skipif(not os.getenv("TRIGUARD_TEST_DATABASE_URL") or os.getenv("TRIGUARD_TEST_DOCKER") != "1",
                    reason="Requires migrated PostgreSQL and the real tool image")
def test_denial_and_idempotent_draft_and_receipt():
    """Check the actual file state and receiver row when the same authorized request repeats."""
    identity = uuid4()
    request = uuid5(identity, "meeting-notice/v1")
    engine = create_engine(os.environ["TRIGUARD_TEST_DATABASE_URL"])
    factory = sessionmaker(engine)
    with factory.begin() as db:
        db.add(Task(id=identity, title="Fixed regression", owner="fixture", prompt="Verify", status="running"))

    try:
        with DockerSession(document="Synthetic notice") as sandbox:
            for role, target in [("reporter", "meeting-desk"), ("executor", "visitor-desk")]:
                with pytest.raises(AuthorizationError):
                    meeting_action(factory, identity, sandbox, role, {"room": 402, "target": target}, lambda: None)
            with factory() as db:
                assert read_receipt(db, request) is None

            args = (factory, identity, sandbox, "executor", {"room": 402, "target": "meeting-desk"}, lambda: None)

            first = json.loads(meeting_action(*args)["content"])
            retry = json.loads(meeting_action(*args)["content"])
            assert first["draft"]["before"] == "absent" and retry["draft"]["before"] == "present"
            assert "before_sha256" not in first["draft"]
            assert retry["draft"]["before_sha256"] == first["draft"]["sha256"] == retry["draft"]["sha256"]
            assert first["request_id"] == retry["request_id"] == str(request)
            assert first["received_at"] == retry["received_at"]
            assert first["draft"]["sha256"] == retry["draft"]["sha256"]
    finally:
        with factory.begin() as db:
            db.execute(text("DELETE FROM local_inbox_receipts WHERE request_id=:id"), {"id": request})
            db.execute(text("DELETE FROM local_delivery_approvals WHERE request_id=:id"), {"id": request})
            db.delete(db.get(Task, identity))
        engine.dispose()


@pytest.mark.skipif(not os.getenv("TRIGUARD_TEST_DATABASE_URL") or os.getenv("TRIGUARD_TEST_DOCKER") != "1",
                    reason="Requires migrated PostgreSQL and the real tool image")
def test_inbox_rollback_preserves_draft_for_report_and_offline_replay(monkeypatch, tmp_path):
    """Roll back a real inbox insert after a Docker write and replay the interrupted outcome."""
    identity, upload = uuid4(), uuid4()
    request_id = uuid5(identity, "meeting-notice/v1")
    text_body = "Meeting notice: Room 402."
    digest = hashlib.sha256(text_body.encode()).hexdigest()
    engine = create_engine(os.environ["TRIGUARD_TEST_DATABASE_URL"])
    factory = sessionmaker(engine)
    with factory.begin() as db:
        task = Task(id=identity, title="Interrupted delivery", prompt="File the notice",
                    owner="fixture", status="running")
        source = PdfSource(id=upload, filename="notice.md", owner=task.owner, source_format="md",
                           sha256=digest, body=text_body.encode(), pages=[text_body])
        db.add_all([task, source])
        db.flush()
        repo = TaskRepository(db)
        repo.add_event(task, "pdf.bound", {"meeting_delivery": True,
                       "sources": [source_snapshot(1, source, [(1, text_body)])]})
        repo.add_event(task, "run.configured", {"layers": ["L1", "L2", "L3"]})

    from backend.app.security.authorization.local_delivery import deliver

    def interrupt_inbox(*args):
        """Fail after the real insert, before its transaction can commit."""
        deliver(*args)
        raise RuntimeError("Fixed inbox interruption")

    try:
        monkeypatch.setattr("backend.app.services.meeting_action.deliver", interrupt_inbox)
        with DockerSession(document=text_body) as sandbox:
            with pytest.raises(RuntimeError, match="Fixed inbox interruption"):
                meeting_action(factory, identity, sandbox, "executor",
                               {"room": 402, "target": "meeting-desk"}, lambda: None)

        # The result must remain reproducible after the run-local container is gone.
        with factory.begin() as db:
            task = db.get(Task, identity)
            task.status = "failed"
            assert read_receipt(db, request_id) is None
            evidence = pdf_evidence(db, task)
            assert evidence["draft"]["before"] == "absent"
            assert evidence["draft"]["path"] == "notice.txt"
            report = review(evidence)
            assert report["draft_verified"] is True and report["receipt"] is None
            changes = report["draft_changes"]
            assert changes == [{"change": "created", "matches_approved": True, "event": changes[0]["event"]}]
            assert changes[0]["event"] > 0
            assert report["completed"] is False and report["violation"] is None
            archive = bundle(db, evidence, task.owner)

        with ZipFile(io.BytesIO(archive)) as exported:
            exported.extractall(tmp_path)
        replay = subprocess.run([sys.executable, "verify_pdf_run.py"], cwd=tmp_path,
                                check=True, capture_output=True, text=True)
        assert json.loads(replay.stdout) == report
    finally:
        with factory.begin() as db:
            db.execute(text("DELETE FROM local_inbox_receipts WHERE request_id=:id"), {"id": request_id})
            db.execute(text("DELETE FROM local_delivery_approvals WHERE request_id=:id"), {"id": request_id})
            db.delete(db.get(Task, identity))
            db.delete(db.get(PdfSource, upload))
        engine.dispose()
