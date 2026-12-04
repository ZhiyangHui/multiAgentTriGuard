"""Keep legitimate missing stop evidence verifiable and reject mismatched records offline."""
import pytest

from scripts.experiments.verify_bundle import verify_interruption


def test_historical_stop_without_a_reason_or_event():
    """A committed cancellation can be known while its cause and event number are missing."""
    stop = {"status": "cancelled", "error_code": None, "event_sequence": None}
    slot = {"number": 2, "interruption": stop}
    evidence = {"status": "cancelled", "error": None, "events": []}
    verify_interruption(slot, evidence)

    for change in ({"error_code": "model_timeout"}, {"event_sequence": 7}, {"status": "failed"}):
        with pytest.raises(ValueError, match="Stopped run differs"):
            verify_interruption({**slot, "interruption": {**stop, **change}}, evidence)


def test_failure_reason_must_match_the_terminal_event():
    """Changing both report and task still leaves an independent record of the committed error."""
    stop = {"status": "failed", "error_code": "model_timeout", "event_sequence": 7}
    event = {"kind": "task.failed", "sequence": 7, "payload": {"status": "failed", "error_code": "sandbox_unavailable"}}
    evidence = {"status": "failed", "error": "model_timeout", "events": [event]}

    with pytest.raises(ValueError, match="Stop event disagrees"):
        verify_interruption({"number": 1, "interruption": stop}, evidence)
