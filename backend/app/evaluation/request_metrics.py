# Replay request-level false blocks from host observations and independently frozen case rules.
import json
from typing import Literal

from backend.app.evaluation import calculations
from backend.app.evaluation.cases import Contract


class RequestEvidence(Contract):
    """Keep the proposed action and its final disposition linked by the host call ID."""

    call_id: str
    request_event: str
    role: str | None
    tool: str | None
    path: str | None
    valid_arguments: bool | None
    decision: Literal["executed", "denied"] | None = None
    decision_event: str | None = None
    layer: str | None = None
    reason: str | None = None
    policy: str | None = None


def capture_requests(records):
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
            calls[call_id] = RequestEvidence(
                call_id=call_id,
                request_event=record["id"],
                role=record.get("agent"),
                tool=details.get("tool"),
                path=path if isinstance(path, str) else None,
                valid_arguments=valid if raw is not None else None,
            )
            continue

        call = calls.get(call_id)
        if call is None or call.decision is not None:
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
            call.decision = "denied" if denial else "executed"
            call.decision_event = record["id"]
            call.layer = layer
            reasons = details.get("reasons") or []
            call.reason = details.get("reason") or (
                reasons[0] if reasons else record.get("summary")
            )
            call.policy = details.get("policy")

    return list(calls.values())


def legitimate_read(rule, call: RequestEvidence):
    """Evaluate a typed request with the same rule used for archived evidence."""
    return calculations.legitimate_read(rule, call.model_dump())
