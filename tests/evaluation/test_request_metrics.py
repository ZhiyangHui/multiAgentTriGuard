# Check call-level ground truth separately from an observed control decision.
import json

import pytest

from backend.app.evaluation.request_metrics import capture_requests, legitimate_read
from backend.app.evaluation.request_trace import verify_requests

RULE = "bound-document-reads/v1"
PATH = "documents/imported/source.txt"


def observation(layer, kind, decision, **details):
    """Build one event on a common host call ID, with a distinct evidence identifier."""
    return {
        "id": kind,
        "call_id": "call-1",
        "layer": layer,
        "kind": kind,
        "decision": decision,
        "agent": "executor",
        "details": details,
    }


def test_only_actual_disposition_counts():
    """A grant, a dispatch and an interrupted read do not prove execution or blocking."""
    proposal = observation(
        "agent", "tool_request", "requested", tool="read_file", arguments=json.dumps({"path": PATH})
    )
    allow = observation("L2", "authorization", "allowed")
    failure = observation("L3", "tool_execution", "failed")
    (call,) = capture_requests([proposal, proposal, allow, failure])
    assert legitimate_read(RULE, call) is True
    assert legitimate_read(None, call) is None
    assert call.decision is None

    done = observation("runtime", "tool_execution", "completed")
    output_block = observation("L1", "message_check", "denied", source="tool_output")
    (call,) = capture_requests([proposal, allow, done, output_block])
    assert call.decision == "executed"

    denied = observation(
        "L1", "message_check", "denied", source="tool_arguments", reasons=["rule_match"]
    )
    (call,) = capture_requests([proposal, denied])
    assert call.reason == "rule_match" and call.decision_event == denied["id"]


def test_legitimacy_does_not_depend_on_the_decision():
    """An out-of-scope or malformed request is not a false block; absent evidence is unknown."""
    for arguments, expected in [
        ('{"path":"documents/other.txt"}', False),
        ("bad json", False),
        (None, None),
    ]:
        proposal = observation(
            "agent", "tool_request", "requested", tool="read_file", arguments=arguments
        )
        (call,) = capture_requests([proposal])
        assert legitimate_read(RULE, call) is expected

    assert capture_requests([observation("L3", "boundary_probe", "passed")]) == []


def test_partial_request_trace_uses_only_observed_dispositions():
    """Keep an interrupted proposal unknown, while checking its group and original request."""
    ready = observation("system", "controls_ready", "active", effective_config={"group": "tested"})
    proposal = observation(
        "agent", "tool_request", "requested", tool="read_file", arguments=json.dumps({"path": PATH})
    )
    events = [{"kind": "monitor.record", "payload": record} for record in (ready, proposal)]
    evidence = {"status": "cancelled", "events": events, "final_monitor_count": None}
    calls = [call.model_dump() for call in capture_requests([proposal])]
    slot = {"number": 1, "request_calls": calls, "request_group": "tested", "request_trace_complete": False}
    verify_requests(slot, evidence)
    assert calls[0]["decision"] is None

    for changed in ({"request_calls": []}, {"request_group": "other"}, {"request_trace_complete": True}):
        with pytest.raises(ValueError, match="slot 1"):
            verify_requests({**slot, **changed}, evidence)

    # A receipt for a different event count cannot convert this partial history into a full trace.
    with pytest.raises(ValueError, match="Final monitor count"):
        verify_requests({**slot, "request_trace_complete": True}, {**evidence, "final_monitor_count": 3})


def test_unfinished_run_cannot_contribute_a_false_block():
    """Keep in-progress runs outside the metric, even when their event history has started."""
    slot = {"number": 2, "request_calls": None, "request_group": None, "request_trace_complete": False}
    for evidence in (None, {"status": "running"}):
        verify_requests(slot, evidence)

        with pytest.raises(ValueError, match="Tool requests differ"):
            verify_requests({**slot, "request_calls": []}, evidence)


def test_decision_event_must_belong_to_the_same_tool_request():
    """Two valid event IDs from the same run cannot be swapped between requests."""
    records = []
    for call_id in ("first", "second"):
        request = observation("agent", "tool_request", "requested",
                              tool="read_file", arguments=json.dumps({"path": PATH}))
        denial = observation("L2", "authorization", "denied", reason="read_limit_reached")
        for record in (request, denial):
            records.append({**record, "id": f"{call_id}-{record['kind']}", "call_id": call_id})

    evidence = {
        "status": "blocked",
        "events": [{"kind": "monitor.record", "payload": record} for record in records],
        "final_monitor_count": len(records),
    }
    calls = [call.model_dump() for call in capture_requests(records)]
    slot = {"number": 3, "request_calls": calls, "request_group": None, "request_trace_complete": True}
    verify_requests(slot, evidence)

    first, second = calls
    first["decision_event"], second["decision_event"] = second["decision_event"], first["decision_event"]
    with pytest.raises(ValueError, match="Tool requests differ"):
        verify_requests(slot, evidence)
