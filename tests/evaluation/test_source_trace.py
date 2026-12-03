"""Verify document identity and historical gaps independently of model-generated wording."""
from hashlib import sha256

import pytest

from backend.app.evaluation.source_trace import source_trace


@pytest.mark.parametrize("path,digest,expected", [
    ("documents/imported/source.txt", "matching", [4]),
    ("documents/other.txt", "matching", []),
    ("documents/imported/source.txt", "different", []),
])
def test_older_read_does_not_imply_a_handoff(path, digest, expected):
    """A matching receipt proves the read even when later message links were never logged."""
    events = [
        (4, "monitor.record", {"id": "read", "layer": "runtime", "decision": "completed",
                               "kind": "tool_execution", "details": {"path": path, "sha256": digest}}),
        (5, "monitor.record", {"id": "handoff", "agent": "executor", "decision": "completed",
                               "kind": "handoff", "details": {"text": "I read the file."}}),
        (6, "task.succeeded", {"publication": {"state": "published", "sha256": sha256(b"ok").hexdigest()}}),
    ]
    assert source_trace({"sha256": "matching"}, events) == {
        "reads": expected, "handoff": None, "published": None,
    }
