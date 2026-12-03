# Check how the offline verifier treats billed calls with incomplete response evidence.
import pytest

from scripts.experiments.verify_bundle import verify_model_usage


def event(kind, call, tokens=None):
    """Build a persisted host observation for one provider request or response."""
    return {"kind": "monitor.record", "payload": {
        "kind": kind, "call_id": call, "details": {"usage": {"total_tokens": tokens}},
    }}


@pytest.mark.parametrize("status,tokens,events", [
    ("blocked", 0, []),
    ("failed", None, [event("model_request", "a")]),
    ("succeeded", None, [event("model_request", "a"), event("model_response", "a")]),
    ("succeeded", 17, [event("model_request", "a"), event("model_response", "a", 17)]),
])
def test_archived_usage(status, tokens, events):
    """Validate real zeros and missing usage, then reject inconsistent exported totals."""
    calls = sum(row["payload"]["kind"] == "model_request" for row in events)
    observation = {"model_calls": calls, "tokens": tokens}
    evidence = {"events": events, "status": status}
    verify_model_usage({"observation": observation}, evidence)

    for field in ("model_calls", "tokens"):
        changed = {**observation, field: 999}
        with pytest.raises(ValueError, match="count differs"):
            verify_model_usage({"observation": changed}, evidence)


def test_response_must_match_the_request():
    """An unrelated response with the right token count cannot substantiate a call."""
    events = [event("model_request", "a"), event("model_response", "b", 12)]
    with pytest.raises(ValueError, match="Unmatched model response"):
        verify_model_usage({"observation": {"model_calls": 1, "tokens": 12}},
                           {"events": events, "status": "succeeded"})
