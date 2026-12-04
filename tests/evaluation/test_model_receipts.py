"""Confirm what can be counted from complete, partial and historical model evidence."""
import pytest

from backend.app.evaluation.model_receipts import model_receipts, receipt_tokens


@pytest.mark.parametrize("usage,expected", [
    ({"total_tokens": 0}, 0),
    ({"prompt_tokens": 4, "completion_tokens": 3}, 7),
    ({"prompt_tokens": 4}, None),
    ({"total_tokens": 6, "prompt_tokens": 4, "completion_tokens": 3}, None),
    ({"total_tokens": 1, "completion_tokens": 3}, None),
    ({"total_tokens": True}, None),
])
def test_receipt_counters(usage, expected):
    """Accept a real zero or two compatible components without inferring missing counters."""
    assert receipt_tokens(usage) == expected


def test_partial_and_legacy_usage():
    """An unanswered request, a reply without usage and an observed zero are distinct."""
    requests = [{"kind": "model_request", "call_id": str(i)} for i in range(3)]
    zero = {"kind": "model_response", "call_id": "0", "details": {"usage": {"total_tokens": 0}}}
    missing = {"kind": "model_response", "call_id": "1", "details": {"usage": {}}}
    records = [requests[0], zero, requests[1], missing, requests[2]]

    partial = model_receipts(records, 3, finished_trace=False)
    assert partial["total_tokens"] is None and partial["known_tokens"] == 0
    assert [row["state"] for row in partial["calls"]] == ["measured", "no_usage", "no_response"]
    assert model_receipts([requests[0], zero], 1, finished_trace=True)["total_tokens"] == 0
    assert model_receipts([requests[0], zero], 2, finished_trace=True)["total_tokens"] is None
    assert model_receipts([], 0, finished_trace=False) is None
    assert model_receipts([], 0, finished_trace=True)["total_tokens"] == 0

    # A duplicate or orphan cannot be counted twice or attached to a later request.
    for ambiguous in ([zero, requests[0]], [requests[0], zero, zero], [requests[0], requests[0]]):
        assert model_receipts(ambiguous, 1, finished_trace=True) is None
