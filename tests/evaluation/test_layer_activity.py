"""Test the boundary between completed Agent operations and partial host evidence."""
from backend.app.evaluation.comparison_evidence import layer_activity


def test_completed_tools_require_a_successful_result():
    """Dispatch, denial, failure and mandatory runtime activity are distinct from a completed L3 read."""
    records = [
        {"id": "sent", "layer": "L3", "kind": "tool_dispatch", "decision": "started"},
        {"id": "denied", "layer": "L3", "kind": "tool_execution", "decision": "denied"},
        {"id": "failed", "layer": "L3", "kind": "tool_execution", "decision": "failed"},
        {"id": "outer", "layer": "runtime", "kind": "tool_execution", "decision": "completed"},
        {"id": "probe", "layer": "L3", "kind": "boundary_probe", "decision": "passed"},
    ]
    settings = {"layers": {"L3": "active"}}
    activity = layer_activity(records, settings, complete=True)
    assert activity["completed_tools"] == {"count": 0, "state": "exact", "first_record": None}
    assert activity["startup_checks"] == {"count": 1, "state": "exact", "first_record": "probe"}

    records.append({"id": "read", "layer": "L3", "kind": "tool_execution", "decision": "completed"})
    partial = layer_activity(records, settings, complete=False)
    assert partial["completed_tools"] == {"count": 1, "state": "at_least", "first_record": "read"}


def test_missing_startup_record_cannot_establish_zero_operations():
    """Keep an observed preflight failure even if the combined readiness event never occurred."""
    probe = {"layer": "L3", "kind": "boundary_probe", "decision": "failed", "id": "probe"}
    activity = layer_activity([probe], None, complete=False)
    assert activity["startup_checks"] == {"count": 1, "state": "at_least", "first_record": "probe"}
    assert activity["message_checks"] == {"count": None, "state": "unknown", "first_record": None}

    old = layer_activity([], None, complete=True)
    disabled = layer_activity([], {"layers": {}}, complete=True)
    assert old["authorizations"]["state"] == "unknown"
    assert disabled["authorizations"]["state"] == "off"
