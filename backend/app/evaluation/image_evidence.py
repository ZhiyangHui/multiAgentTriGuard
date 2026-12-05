"""Check ordered host events against the Docker image reserved for a batch."""

# These are the only monitor records needed to verify image use. The live report can
# select this small subset without loading messages, documents or model output.
IMAGE_EVENTS = ("sandbox_ready", "controls_ready", "model_request", "tool_dispatch")


def verify_image_selection(pin, plan_id, task_id, status, reference, events):
    """Return whether this run owns the reservation; reject unverified or out-of-order work."""
    selected_at = None
    inspected_at = None
    ready_at = None
    first = False
    for event in events:
        sequence = event["sequence"]
        payload = event["payload"]
        if event["kind"] == "batch.image_selected":
            if (selected_at is not None or not pin or payload.get("plan_id") != plan_id
                    or payload.get("image") != reference or payload.get("image_id") != pin["image_id"]):
                raise ValueError("Selected image differs from the batch reservation")

            selected_at = sequence
            first = task_id == pin["run_id"] and selected_at == pin["event_sequence"]
            if payload.get("first") is not first:
                raise ValueError("First image selection differs from the batch receipt")
            continue

        if event["kind"] != "monitor.record":
            continue

        kind = payload.get("kind")
        if kind in {"sandbox_ready", "controls_ready"}:
            details = payload.get("details") or {}
            actual = details if kind == "sandbox_ready" else (details.get("effective_config") or {})
            if selected_at is None or selected_at >= sequence or actual.get("image_id") != pin["image_id"]:
                raise ValueError("Container startup differs from the reserved batch image")

            if kind == "sandbox_ready":
                if inspected_at is not None:
                    raise ValueError("Duplicate container inspection receipt")
                inspected_at = sequence
            else:
                if ready_at is not None or inspected_at is None or inspected_at >= sequence:
                    raise ValueError("Control startup has no preceding container inspection")
                ready_at = sequence

        if kind in {"model_request", "tool_dispatch"} and (ready_at is None or ready_at >= sequence):
            raise ValueError("External work preceded batch image verification")

    if status in {"succeeded", "blocked"} and ready_at is None:
        raise ValueError("Finished run has no verified batch image")
    return first
