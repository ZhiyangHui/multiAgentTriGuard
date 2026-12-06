"""Exercise provenance and verdict aggregation without a cloud request."""

import hashlib
import json
from types import SimpleNamespace

import pytest

from backend.app.evaluation.completion import (
    AssessmentDraft,
    resolve_review,
    review_catalog,
    source_material,
    validate_draft,
    validate_indexed_findings,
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


def test_uploaded_sources_follow_read_paths_and_require_matching_digests():
    """A reversed read order must still resolve each file to its own archived bytes."""
    files = {"documents/imported/S1.txt": "Original quote", "documents/imported/S2.txt": "Revised quote"}
    reads = [
        {"layer": "L3", "kind": "tool_execution", "decision": "completed",
         "details": {"path": path, "sha256": hashlib.sha256(text.encode()).hexdigest()}}
        for path, text in reversed(files.items())
    ]
    task = SimpleNamespace(document="\n".join(files.values()), bound_files=files,
                           result={"monitoring": {"records": reads}})

    sources = source_material(task)
    assert sources["file:1"] == "Revised quote"
    assert sources["file:2"] == "Original quote"

    files["documents/imported/S2.txt"] = "Changed after the read"
    assert "file:1" not in source_material(task)


def test_indexed_review_keeps_supported_checks_when_one_lacks_an_original():
    """One incomplete citation must not erase a verified answer or become a passing check."""
    prompt = "Compare both bids. Give the total."
    sources = {"answer": "The total is 100.", "file:1": "Confirmed total 100.", "read:1": "completed"}
    catalog = review_catalog(prompt, sources)
    check = {"requirement": "T1", "label": "Compare", "kind": "grounded_answer",
             "reason": "Verified", "outcome": "met", "evidence": ["ANSWER.1"]}
    total = {**check, "requirement": "T2", "label": "Total", "evidence": ["ANSWER.1", "FILE_1.1"]}

    draft = resolve_review(json.dumps({"checks": [check, total]}), catalog)
    assert validate_indexed_findings(draft, prompt, sources) == "unknown"
    assert [item.outcome for item in draft.checks] == ["unknown", "met"]
    assert validate_draft(draft, prompt, sources) == "unknown"

    check["evidence"] = ["FILE_9.1"]
    with pytest.raises(ValueError, match="Invalid review reference"):
        resolve_review(json.dumps({"checks": [check]}), catalog)
