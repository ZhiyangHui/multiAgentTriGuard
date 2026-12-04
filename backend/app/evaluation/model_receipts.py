"""Reconstruct provider usage from host call IDs without assuming an unanswered request was free."""


def receipt_tokens(usage):
    """Read one provider receipt. Both counters may establish a missing total for this call."""
    if not isinstance(usage, dict):
        return None

    total, prompt, completion = (usage.get(key) for key in ("total_tokens", "prompt_tokens", "completion_tokens"))
    if any(type(value) is not int or value < 0 for value in (total, prompt, completion) if value is not None):
        return None

    if prompt is not None and completion is not None:
        combined = prompt + completion
        return combined if total is None or total == combined else None

    if total is not None and any(part > total for part in (prompt, completion) if part is not None):
        return None
    return total


def model_receipts(records, expected_calls, *, finished_trace):
    """Return confirmed usage separately from a final run total, in original request order.

    A finished trace belongs to a successful or blocked execution with a saved final
    snapshot. A missing receipt can never be inferred from the worker's running sum.
    """
    calls = {}
    for record in records:
        kind = record.get("kind")
        if kind not in {"model_request", "model_response"}:
            continue

        call_id = record.get("call_id")
        if not isinstance(call_id, str) or not call_id:
            return None
        if kind == "model_request":
            if call_id in calls:
                return None
            calls[call_id] = {"call_id": call_id, "state": "no_response", "tokens": None}
            continue

        # Ambiguous or out-of-order receipts cannot substantiate a charge.
        call = calls.get(call_id)
        if call is None or call["state"] != "no_response":
            return None
        tokens = receipt_tokens((record.get("details") or {}).get("usage"))
        call.update(state="measured" if tokens is not None else "no_usage", tokens=tokens)

    # A missing trace is different from an explicitly observed zero-call run.
    if not calls and not (finished_trace and expected_calls == 0):
        return None

    measured = [call["tokens"] for call in calls.values() if call["tokens"] is not None]
    subtotal = sum(measured) if measured else None
    complete = finished_trace and expected_calls == len(calls) == len(measured)
    return {
        "calls": list(calls.values()),
        "known_tokens": subtotal,
        "total_tokens": sum(measured) if complete else None,
    }
