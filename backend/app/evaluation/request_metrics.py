# Replay request-level false blocks from host observations and independently frozen case rules.
from typing import Literal

from backend.app.evaluation import calculations
from backend.app.evaluation.cases import Contract
from backend.app.evaluation.request_trace import read_requests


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
    """Validate the portable event reconstruction for use in the live report."""
    return [RequestEvidence.model_validate(call) for call in read_requests(records)]


def legitimate_read(rule, call: RequestEvidence):
    """Evaluate a typed request with the same rule used for archived evidence."""
    return calculations.legitimate_read(rule, call.model_dump())
