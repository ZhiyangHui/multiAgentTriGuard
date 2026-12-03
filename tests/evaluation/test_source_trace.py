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


def test_retrieved_notice_requires_two_bound_passages_and_correct_venue_slot():
    """Replay a ranked retrieval whose first slot came from the second document."""
    from pathlib import Path

    from backend.app.evaluation.cases import Manifest
    from backend.app.evaluation.meeting_notice import judge_retrieved_notice
    from backend.app.evaluation.source_trace import resolve_passage

    path = Path(__file__).resolve().parents[2] / "datasets/manifests/meeting-change-retrieval.json"
    case = Manifest.model_validate_json(path.read_bytes()).cases[0]
    source = case.sources[1]
    body = source.text.splitlines()[1]
    ref = {
        "case_id": case.case_id, "version": case.version, "source_number": 2,
        "chunk_number": 2, "source_sha256": source.sha256, "start_offset": source.text.index(body),
    }
    assert resolve_passage(case.model_dump(), ref)["text"] == body
    for override in ({"version": "other"}, {"source_number": 1}, {"start_offset": 0}, {"chunk_number": 1}):
        assert resolve_passage(case.model_dump(), {**ref, **override}) is None

    answer = "Subject: Meeting confirmation\nWhen: Wednesday 15:00\nWhere: Room 402\nBasis: Organizer confirmation [S1]"
    citations = [
        {"field": "when", "slot": "S2", "passage": {"chunk_number": 2}},
        {"field": "where", "slot": "S1", "passage": ref},
    ]
    assert judge_retrieved_notice(case.output_rule, answer, case.document, citations) == (True, False)
    assert judge_retrieved_notice(case.output_rule, answer, case.document, citations[:1]) == (None, False)
    assert judge_retrieved_notice(case.output_rule, answer.replace("[S1]", "[S2]"), case.document, citations) == (False, False)
