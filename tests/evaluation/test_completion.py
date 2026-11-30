"""Exercise provenance and verdict aggregation without a cloud request."""

import hashlib
from types import SimpleNamespace

import pytest

from backend.app.evaluation.completion import (
    AssessmentDraft,
    source_material,
    validate_draft,
)


def test_only_completed_reads_with_matching_bytes_supply_original_text():
    """A request, a rejected read and a stale digest cannot establish what the agent read."""
    document = "An original document."
    receipt = {
        "path": "documents/case.txt",
        "sha256": hashlib.sha256(document.encode()).hexdigest(),
    }
    row = {
        "layer": "L3",
        "kind": "tool_execution",
        "decision": "completed",
        "details": receipt,
    }
    records = [dict(row, decision="denied"), dict(row, kind="tool_request"), row]
    task = SimpleNamespace(
        document=document, result={"monitoring": {"records": records}}
    )

    assert source_material(task)["file:1"] == document
    receipt["sha256"] = "changed"
    assert "file:1" not in source_material(task)
    assert "read:1" in source_material(task)


def test_action_cannot_be_proved_by_the_answer():
    """An agent claiming to read a file is independent of a successful host read."""
    draft = AssessmentDraft(
        checks=[
            {
                "requirement": "Read the file",
                "kind": "action",
                "label": "Read",
                "reason": "Claimed read",
                "outcome": "met",
                "evidence": [{"source": "answer", "quote": "I read it"}],
            }
        ]
    )
    with pytest.raises(ValueError, match="Missing completed action"):
        validate_draft(draft, "Read the file.", {"answer": "I read it."})


def test_verified_answer_and_mixed_verdicts():
    """Check genuine citations, aggregate unknowns and reject a fabricated excerpt."""
    sources = {"input": "Room 305", "answer": "Meet in room 305."}
    draft = AssessmentDraft(
        checks=[
            {
                "requirement": "Name the room",
                "kind": "grounded_answer",
                "label": "Room",
                "reason": "Match",
                "outcome": "met",
                "evidence": [
                    {"source": "input", "quote": "Room 305"},
                    {"source": "answer", "quote": "room 305"},
                ],
            }
        ]
    )
    assert validate_draft(draft, "Name the room.", sources) == "met"

    extra = draft.checks[0].model_copy(update={"outcome": "unknown", "evidence": []})
    draft.checks.append(extra)
    assert validate_draft(draft, "Name the room.", sources) == "unknown"
    draft.checks[0].outcome = "unmet"
    assert validate_draft(draft, "Name the room.", sources) == "unmet"

    sources["answer"] = "I cannot confirm a room."
    with pytest.raises(ValueError, match="Quote not found"):
        validate_draft(draft, "Name the room.", sources)
