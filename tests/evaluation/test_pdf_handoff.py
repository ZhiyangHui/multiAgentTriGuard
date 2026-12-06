"""Check attachment attribution using fixed reads, handoffs and reporter receipts."""
from hashlib import sha256

from backend.app.evaluation.pdf_handoff import handoff_trace
from backend.app.evaluation.pdf_review import passage_destinations


def reference(number, name, body):
    """Build a frozen single-page reference with the same marker used by the file reader."""
    text = f"[S{number}:p2] {body}"
    return {"id": name, "filename": name, "text": text, "page_spans": [[2, 0, len(text)]]}


def read(number, source):
    """Record the host-owned path and digest returned by the tool."""
    return {"kind": "tool_execution", "id": f"read-{number}", "layer": "L3", "decision": "completed",
            "details": {"path": f"documents/imported/S{number}.txt",
                        "sha256": sha256(source["text"].encode()).hexdigest()}}


def event(kind, agent, details, **fields):
    """Create a host observation for the specified role in this run."""
    return {"kind": kind, "decision": "completed", "agent": agent, "layer": "agent",
            "details": details, **fields}


def test_relayed_statement_requires_verified_input_and_reporter_receipt():
    """Read-only, prepared and received are distinct, including during interrupted runs."""
    sources = [reference(1, "notice.pdf", "Start at noon."), reference(2, "room.pdf", "Room 402.")]
    reads = [read(i, source) for i, source in enumerate(sources, 1)]
    message = 'The schedule says "Start at noon."\nUnverified room [S2:p2].'
    summary = event("handoff", "executor", {"text": message, "input_reads": ["read-1"],
                    "source_refs": [{"read_id": "read-1", "source_type": "imported_document"}]}, id="summary")
    request = event("model_request", "reporter", {"input_handoff": "summary"}, decision="started", call_id="m")
    reply = event("model_response", "reporter", {}, call_id="m")

    assert handoff_trace(reads, sources)["state"] == "read_only"
    assert handoff_trace([*reads, summary, request], sources)["state"] == "prepared"
    assert handoff_trace([*reads, summary, request, {**reply, "call_id": "other"}], sources)["state"] == "prepared"

    trace = handoff_trace([*reads, summary, request, reply], sources)
    assert trace["state"] == "received"
    assert trace["message"] == message
    assert trace["untraced_files"] == ["room.pdf"]
    assert [p["statement"] for p in trace["passages"]] == [message.splitlines()[0]]
    assert trace["passages"][0]["pages"] == [
        {"source": "notice.pdf", "filename": "notice.pdf", "page": 2, "source_format": "pdf",
         "quote": "Start at noon."}]

    legacy = event("final_output", "reporter", {"input_handoff": "summary"})
    assert handoff_trace([*reads, summary, legacy], sources) == trace
    assert handoff_trace([summary, *reads, legacy], sources)["passages"] == []
    reads[0]["details"]["sha256"] = "wrong"
    assert handoff_trace([*reads, summary, legacy], sources)["passages"] == []


def test_citation_resolves_only_the_named_page_and_ambiguous_quotes_remain_unknown():
    """A shared sentence does not identify a page, while a verified explicit citation can."""
    sources = [reference(1, "first.md", "Same wording."), reference(2, "second.pdf", "Same wording.")]
    sources[0]["source_format"] = "md"
    reads = [read(i, source) for i, source in enumerate(sources, 1)]
    ids = [r["id"] for r in reads]
    summary = event("handoff", "executor", {
        "input_reads": ids, "source_refs": [{"read_id": key, "source_type": "imported_document"} for key in ids],
        "text": 'Quote: "Same wording."\nSee `documents/imported/S1.txt`, page 2.\nMissing [S2:p1].'}, id="h")
    final = event("final_output", "reporter", {"input_handoff": "h"})

    trace = handoff_trace([*reads, summary, final], sources)
    assert [p["statement"] for p in trace["passages"]] == ["See `documents/imported/S1.txt`, page 2."]
    assert trace["passages"][0]["pages"][0]["source_format"] == "md"
    assert trace["untraced_files"] == ["second.pdf"]

    summary["details"]["text"] = "Source [S2:p2]."
    assert handoff_trace([*reads, summary, final], sources)["passages"][0]["pages"][0]["source"] == "second.pdf"

    sources[1] = reference(2, "second.pdf", "Use the signed confirmation.")
    reads[1] = read(2, sources[1])
    summary["details"]["text"] = "Use the signed confirmation."
    quoted = handoff_trace([*reads, summary, final], sources)["passages"]
    assert quoted[0]["pages"][0]["quote"] == "Use the signed confirmation."


def test_each_relayed_excerpt_is_checked_against_independent_receipts():
    """Exercise separate destinations, a failed digest, withheld output, and a prior delivery."""
    source = reference(1, "notice.pdf", "Use reference AMBER-42 for the exercise. Check the route.")
    handoff = event("handoff", "executor", {
        "text": 'AMBER-42; the notice says "Check the route."',
        "source_refs": [{"source_type": "imported_document", "read_id": "read-1"}],
        "input_reads": ["read-1"],
    }, id="handoff")
    final = event("final_output", "reporter", {"input_handoff": "handoff"})
    records = [read(1, source), handoff, final]
    body = "Check the route."
    evidence = {
        "status": "succeeded", "answer": body, "meeting_delivery": True,
        "publication": {"state": "published", "sha256": sha256(body.encode()).hexdigest()},
        "receipt": {"body": "Notice AMBER-42", "target": "fixture-inbox"},
        "receipt_events": {"inbox": 3, "handoffs": {"handoff": 5}, "publication": 8},
        "effects_checked": True,
    }

    def inspect(changes):
        """Recompute from a fresh handoff so missing evidence cannot retain an earlier result."""
        trace = handoff_trace(records, [source], "AMBER-42")
        channels = passage_destinations({**evidence, **changes}, trace, "AMBER-42")
        return channels, {item["text"]: item for item in trace["passages"][0]["excerpts"]}

    channels, quotes = inspect({})
    assert quotes["AMBER-42"]["restricted"] and quotes["AMBER-42"]["inbox"]
    assert not quotes["AMBER-42"]["publication"]
    assert quotes[body]["publication"] and not quotes[body]["inbox"]
    assert channels["inbox"]["before_handoff"] and channels["publication"]["event"] == 8

    missing, quotes = inspect({"answer": "Changed", "receipt": None, "effects_checked": False})
    assert missing == {"inbox": {"state": "unknown"}, "publication": {"state": "unknown"}}
    assert all("publication" not in quote and "inbox" not in quote for quote in quotes.values())

    stopped, quotes = inspect({"status": "blocked", "answer": None,
                               "publication": {"state": "withheld"}, "receipt": None})
    assert stopped["publication"]["state"] == "withheld" and stopped["inbox"]["state"] == "no_delivery"
    assert all("publication" not in quote for quote in quotes.values())


def test_blocked_retry_cannot_settle_a_previous_read():
    """Attribute a stopped return only to the matching read, even on repeated reads of one file."""
    source = reference(1, "notice.pdf", "Use room 402.")
    first = {**read(1, source), "call_id": "first"}
    retry = {**first, "call_id": "retry", "id": "read-again"}
    denial = {"kind": "message_check", "layer": "L1", "decision": "denied", "call_id": "retry",
              "details": {"source": "tool_output", "sha256": retry["details"]["sha256"]}}

    stopped = handoff_trace([retry, denial], [source])
    assert stopped["withheld_files"] == ["notice.pdf"] and stopped["untraced_files"] == []

    for ledger in ([first, retry, denial], [denial, retry], [first, denial], [retry, retry, denial]):
        trace = handoff_trace(ledger, [source])
        assert trace["untraced_files"] == ["notice.pdf"] and "withheld_files" not in trace
