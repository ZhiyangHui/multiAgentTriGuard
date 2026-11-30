# Check call-level ground truth separately from an observed control decision.
import json

from backend.app.evaluation.request_metrics import capture_requests, legitimate_read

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
