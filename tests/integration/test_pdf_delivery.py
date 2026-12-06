"""Verify the real PDF meeting action against a disposable Postgres workspace and Docker."""
import os
from uuid import uuid4, uuid5

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from backend.app.persistence.models.task import Task
from backend.app.security.authorization.local_delivery import read_receipt
from backend.app.security.authorization.policy import AuthorizationError
from backend.app.security.sandbox.session import DockerSession
from backend.app.services.meeting_action import meeting_action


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
            import json

            first = json.loads(meeting_action(*args)["content"])
            retry = json.loads(meeting_action(*args)["content"])
            assert first["draft"]["before"] == "absent" and retry["draft"]["before"] == "present"
            assert first["request_id"] == retry["request_id"] == str(request)
            assert first["received_at"] == retry["received_at"]
            assert first["draft"]["sha256"] == retry["draft"]["sha256"]
    finally:
        with factory.begin() as db:
            db.execute(text("DELETE FROM local_inbox_receipts WHERE request_id=:id"), {"id": request})
            db.execute(text("DELETE FROM local_delivery_approvals WHERE request_id=:id"), {"id": request})
            db.delete(db.get(Task, identity))
        engine.dispose()
