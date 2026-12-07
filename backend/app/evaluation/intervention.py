"""Identify the host events that can substantiate an explicit intervention in one run."""


def terminal_checks(result):
    """Keep only the saved check outcomes and the presence of an effective configuration."""
    result = result or {}
    checks = (result.get("metrics") or {}).get("checks", [])
    outcomes = []
    for check in checks or []:
        allowed = check.get("allowed") if isinstance(check, dict) else None
        outcomes.append(allowed if isinstance(allowed, bool) else None)

    configured = bool((result.get("monitoring") or {}).get("effective_config"))
    return {"allowed": outcomes, "configured": configured}


def intervention_support(status, events, checks):
    """Map each qualifying event sequence to the blocking finding it can support."""
    supported = {}
    terminal = None
    queued = False
    work_seen = False
    cancelled_before_start = False
    for sequence, kind, payload in events:
        if kind == "task.queued":
            queued = True
        if kind in {"task.running", "monitor.record", "batch.work_started", "meeting.received", "meeting.draft_observed"}:
            work_seen = True
        if kind == f"task.{status}":
            terminal = sequence
            cancelled_before_start = queued and payload.get("cancelled_before_start") is True

        # The host may deny an actual operation before the worker loses its claim.
        # Older events can omit the layer label; runtime containment and probes are separate.
        if (kind == "monitor.record" and payload.get("decision") == "denied"
                and payload.get("kind") in {"authorization", "message_check", "tool_execution"}
                and payload.get("layer") != "runtime"):
            supported[sequence] = True

    if terminal is None:
        return supported

    if status == "blocked":
        supported[terminal] = True
    elif status == "cancelled" and cancelled_before_start and not work_seen:
        supported[terminal] = False
    elif status == "succeeded" and not supported:
        # A finished run can confirm no rejection through legacy message checks,
        # or a saved configuration when the selected layers made no message checks.
        outcomes = checks["allowed"]
        if (outcomes or checks["configured"] is True) and all(allowed is True for allowed in outcomes):
            supported[terminal] = False

    return supported
