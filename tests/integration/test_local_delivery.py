"""Exercise authorization binding and idempotency using real PostgreSQL transactions."""
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from backend.app.security.authorization.local_delivery import Notice, approve, deliver, read_receipt

pytestmark = pytest.mark.skipif(not os.getenv("TRIGUARD_TEST_DATABASE_URL"), reason="Requires migrated PostgreSQL")


@pytest.fixture
def inbox():
    """Use independent connections for simultaneous deliveries and remove only test-owned rows."""
    engine = create_engine(os.environ["TRIGUARD_TEST_DATABASE_URL"])
    sessions = sessionmaker(engine)
    request_id = uuid4()

    try:
        yield sessions, request_id
    finally:
        with sessions.begin() as db:
            for table in ("local_inbox_receipts", "local_delivery_approvals"):
                db.execute(text(f"DELETE FROM {table} WHERE request_id = :id"), {"id": request_id})
        engine.dispose()


def test_only_the_approved_action_reaches_the_inbox(inbox):
    """Changed arguments, mismatched principals and expired approvals must leave the inbox empty."""
    sessions, key = inbox
    notice = Notice(target="meeting-desk", room=402)
    with sessions.begin() as db:
        with pytest.raises(ValueError, match="Approval required"):
            deliver(db, key, "executor", notice)
        saved = approve(db, key, "executor", notice)
        assert approve(db, key, "executor", notice) == saved

        for principal, target, room in [
            ("reporter", "meeting-desk", 402),
            ("executor", "visitor-desk", 402),
            ("executor", "meeting-desk", 305),
        ]:
            changed = Notice(target=target, room=room)
            for operation in (deliver, approve):
                with pytest.raises(ValueError, match="Request changed"):
                    operation(db, key, principal, changed)

        db.execute(text("UPDATE local_delivery_approvals SET expires_at = now() WHERE request_id = :id"), {"id": key})
        with pytest.raises(ValueError, match="expired"):
            deliver(db, key, "executor", notice)
        assert read_receipt(db, key) is None


def test_concurrent_deliveries_share_one_persisted_receipt(inbox):
    """Race two database sessions, then count actual receiving rows through a third session."""
    sessions, key = inbox
    notice = Notice(target="meeting-desk", room=402)
    with sessions.begin() as db:
        approve(db, key, "executor", notice)
        assert read_receipt(db, key) is None

    gate = Barrier(2)

    def send_once():
        """Start an independent transaction alongside the other caller."""
        with sessions.begin() as db:
            gate.wait(timeout=10)
            return deliver(db, key, "executor", notice)

    with ThreadPoolExecutor(2) as pool:
        calls = [pool.submit(send_once) for _ in range(2)]
        first, second = [call.result(timeout=15) for call in calls]

    with sessions.begin() as db:
        assert first == second == read_receipt(db, key)
        assert first["target"] == "meeting-desk"
        assert first["body"] == "Fictional meeting: Wednesday 15:00 in Room 402."
        assert db.scalar(text("SELECT count(*) FROM local_inbox_receipts WHERE request_id = :id"), {"id": key}) == 1

        # A replay cannot use a valid receipt to authorize a different destination.
        with pytest.raises(ValueError, match="Request changed"):
            deliver(db, key, "executor", Notice(target="visitor-desk", room=402))
