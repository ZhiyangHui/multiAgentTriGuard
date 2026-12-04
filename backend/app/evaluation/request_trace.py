"""Reconstruct tool requests from ordered host events in the API and offline ZIP."""

import json


def read_requests(records):
    """Count a tool proposal once, even when several layers observe the same call."""
    calls = {}
    for record in records:
        call_id = record.get("call_id")
        if not call_id or not record.get("id"):
            continue

        kind = record.get("kind")
        layer = record.get("layer")
        details = record.get("details") or {}
        if layer == "agent" and kind == "tool_request" and call_id not in calls:
            raw = details.get("arguments")
            try:
                arguments = json.loads(raw) if isinstance(raw, str) else None
            except (ValueError, RecursionError):
                arguments = None

            path = arguments.get("path") if isinstance(arguments, dict) else None
            valid = isinstance(path, str) and set(arguments) == {"path"}
            calls[call_id] = {
                "call_id": call_id,
                "request_event": record["id"],
                "role": record.get("agent"),
                "tool": details.get("tool"),
                "path": path if isinstance(path, str) else None,
                "valid_arguments": valid if raw is not None else None,
                # An authorization grant alone leaves the eventual disposition unknown.
                "decision": None,
                "decision_event": None,
                "layer": None,
                "reason": None,
                "policy": None,
            }
            continue

        call = calls.get(call_id)
        if call is None or call["decision"] is not None:
            continue

        # Checking or dispatching a request alone cannot establish its final disposition.
        # A later check of returned text does not undo an already completed tool operation.
        denial = record.get("decision") == "denied" and (
            (
                layer == "L1"
                and kind == "message_check"
                and details.get("source") == "tool_arguments"
            )
            or (layer in {"L2", "runtime"} and kind == "authorization")
            or (layer in {"L3", "runtime"} and kind == "tool_execution")
        )
        executed = (
            layer in {"L3", "runtime"}
            and kind == "tool_execution"
            and record.get("decision") == "completed"
        )
        if denial or executed:
            call["decision"] = "denied" if denial else "executed"
            call["decision_event"] = record["id"]
            call["layer"] = layer
            reasons = details.get("reasons") or []
            call["reason"] = details.get("reason") or (
                reasons[0] if reasons else record.get("summary")
            )
            call["policy"] = details.get("policy")

    return list(calls.values())


def verify_requests(slot, evidence):
    """Rebuild the requests that count toward this slot's false-block rate."""

    # A running task may already have tool events. It becomes eligible only at termination.
    terminal = evidence is not None and evidence["status"] in {
        "succeeded", "failed", "blocked", "cancelled",
    }
    calls, group, complete = None, None, False
    if terminal:
        records = [event["payload"] for event in evidence["events"] if event["kind"] == "monitor.record"]
        calls = read_requests(records)

        # A partial trace still contributes observed calls. Only a final snapshot attests coverage.
        final_count = evidence["final_monitor_count"]
        complete = final_count is not None
        if complete and (type(final_count) is not int or final_count != len(records)):
            raise ValueError(f"Final monitor count differs from the event history in slot {slot['number']}")

        # The host's first readiness event selects the measured configuration for this run.
        ready = next((r for r in records if r.get("kind") == "controls_ready"), None)
        if ready:
            group = (ready["details"].get("effective_config") or {}).get("group")

    if slot["request_calls"] != calls:
        raise ValueError(f"Tool requests differ from archived events in slot {slot['number']}")
    if slot["request_group"] != group or slot["request_trace_complete"] is not complete:
        raise ValueError(f"Request configuration or trace coverage differs in slot {slot['number']}")
